"""
TITAN LAYER gateway: OpenAI-compatible API, dashboard API and WebSocket
telemetry.  Inference itself always happens in the llama.cpp process; this
service never computes logits.  Generation is serialised by a single permit so
that shared SSM/KV state cannot be corrupted by concurrent requests.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
from contextlib import asynccontextmanager
from typing import AsyncIterator

import httpx
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import bench, engine as engine_mod, hardware, lab as lab_mod
from .brain import Brain

ROOT = engine_mod.ROOT
WEB_DIST = os.environ.get("TITAN_WEB_DIST") or os.path.join(ROOT, "web", "dist")
CONFIG_DIR = os.path.join(ROOT, "configs")
TITAN_CONFIG = os.path.join(CONFIG_DIR, "titan-config.json")

STATE: dict = {}


def log_event(level: str, source: str, message: str) -> None:
    lab: lab_mod.Lab | None = STATE.get("lab")
    if lab:
        try:
            lab.db.event(level, source, message)
        except Exception:  # noqa: BLE001
            pass


def get_engine() -> engine_mod.Engine:
    return STATE["engine"]


def _model_extra_args(model_path: str | None = None) -> list[str]:
    """Safe per-model overrides. Keeps huge sparse tables off VRAM/RAM pressure."""
    name = os.path.basename(model_path or engine_mod.model_path()).lower()
    args: list[str] = []
    # Qwen4 per-layer embedding table is a 10.7 GiB sparse gather table.
    # Leaving it to default placement makes llama-server map it into host RAM;
    # pinning it to CPU keeps VRAM free. --lazy-mode on (engine default) makes
    # access on-demand so it does not blow up RSS.
    if "qwen4" in name or "per_layer_token_embd" in name:
        args += ["-ot", ".*per_layer_token_embd.*=CPU"]
    return args


_BEST_DEFAULT_CFG = {
    "ctx_size": 102400,
    "cache_type_k": "q4_0",
    "cache_type_v": "q4_0",
    "n_cpu_moe": 22,
    "n_gpu_layers": 99,
    "spec_type": "draft-mtp",
    "spec_draft_n_max": 3,
    "spec_draft_n_min": 0,
    "spec_draft_p_min": -1.0,
    "backend_sampling": True,
    "parallel": 1,
    "flash_attn": True,
    "ubatch_size": 512,
    "batch_size": 2048,
    "load_mode": "auto",
    "lazy_mode": "on",
    "cache_ram_mib": 0,
    "moe_cache_mib": 0,
    "moe_cache_cpu_share": 0.0,
    "threads": 8,
    "threads_batch": 8,
}


def _apply_model_overrides(cfg: engine_mod.ServerConfig) -> engine_mod.ServerConfig:
    extra = _model_extra_args()
    if not extra:
        return cfg
    # avoid duplicates
    have = " ".join(cfg.extra_args)
    for i in range(0, len(extra), 2):
        flag, val = extra[i], extra[i + 1]
        if val not in have:
            cfg.extra_args = list(cfg.extra_args) + [flag, val]
    # Safe default for Qwen4-35B on 16 GB VRAM: don't dump all experts on GPU.
    # User can still override via config/profile.
    name = os.path.basename(engine_mod.model_path()).lower()
    if "qwen4-35b" in name and (cfg.n_cpu_moe is None or cfg.n_cpu_moe == 0):
        cfg.n_cpu_moe = 18 if cfg.ctx_size <= 32768 else (24 if cfg.ctx_size <= 65536 else 28)
        log_event("info", "engine", f"auto ncmoe={cfg.n_cpu_moe} for {name} ctx={cfg.ctx_size}")
    return cfg


def default_config() -> engine_mod.ServerConfig:
    """Load the generated config if present, else a conservative hardware default."""
    cfg = engine_mod.ServerConfig()
    if os.path.exists(TITAN_CONFIG):
        try:
            with open(TITAN_CONFIG, "r", encoding="utf-8") as f:
                doc = json.load(f)
            srv = doc.get("server") or {}
            for k, v in srv.items():
                if hasattr(cfg, k):
                    setattr(cfg, k, v)
        except Exception:  # noqa: BLE001
            pass
    # Safety defaults for 16 GB machines: never let llama.cpp hoard RAM.
    if getattr(cfg, "cache_ram_mib", -1) is None or cfg.cache_ram_mib < 0:
        cfg.cache_ram_mib = 0
    if not getattr(cfg, "lazy_mode", None):
        cfg.lazy_mode = "on"
    # Best-context / best-speed default for Qwen4-35B on this RX 7800 XT
    # (measured): 102,400 ctx, q4_0 KV, 22 CPU-MoE layers, MTP draft-3.
    # Main suite: tg 61.1 tok/s @ 14.07 GiB. UI/profile choices made in the
    # load request still override these fields. With full expert warming the
    # same load measures pp 288.7 / tg 57.7-63.5 (see _warm_full_after_load).
    _aname = os.path.basename(engine_mod.model_path()).lower()
    if "qwen4-35b" in _aname:
        for _k, _v in _BEST_DEFAULT_CFG.items():
            if hasattr(cfg, _k):
                setattr(cfg, _k, _v)
    return cfg


def _warm_full_after_load() -> None:
    """After a successful engine start, page ALL CPU-resident expert tensors
    into the OS cache (10.57 GiB, ~10 s). Measured: first prefill goes from
    133 -> 289 pp/s and decode from ~27 -> 58-63 tg/s with MTP on. Fire-and-
    forget: the warm thread is cancellable from the BRAIN page."""
    brain: Brain = STATE.get("brain")
    if brain is None or not getattr(brain, "loaded", False):
        return
    try:
        res = brain.warm(fraction=1.0)
        if res.get("ok") or res.get("target"):
            log_event("info", "engine",
                      f"full expert warm queued: {res.get('bytes', 0)} bytes, "
                      f"{res.get('tensors', '?')} tensors")
    except Exception as e:  # noqa: BLE001
        log_event("error", "engine", f"post-load warm failed: {e}")


async def telemetry_loop() -> None:
    while True:
        await asyncio.sleep(1.0)
        try:
            eng = get_engine()
            brain: Brain = STATE["brain"]
            tele = STATE["telemetry"].snapshot()
            # attribute the latest generated tokens to layer execution counters
            pending = getattr(brain, "_pending_access", None)
            if pending:
                names, n = pending
                brain.db.bump_access(names[:64], n)
                brain._pending_access = None
            tele["engine"] = {"state": eng.state, "ready": eng.ready}
            STATE["last_telemetry"] = tele
            if STATE.get("ws_clients"):
                msg = json.dumps({"type": "telemetry", "data": build_status(light=True)})
                dead = []
                for ws in list(STATE["ws_clients"]):
                    try:
                        await ws.send_text(msg)
                    except Exception:  # noqa: BLE001
                        dead.append(ws)
                for ws in dead:
                    STATE["ws_clients"].discard(ws)
        except Exception as e:  # noqa: BLE001
            log_event("error", "telemetry", str(e))


@asynccontextmanager
async def lifespan(app: FastAPI):
    eng = engine_mod.Engine(log=lambda name, data: log_event(
        "info", "engine", f"{name} {json.dumps(data, default=str)[:500]}"))
    tele = hardware.Telemetry()
    tele.start()
    eng.telemetry = tele
    brain = Brain(log=log_event)
    lab = lab_mod.Lab(eng, brain, tele, log=log_event)
    STATE.update({"engine": eng, "telemetry": tele, "brain": brain, "lab": lab,
                  "ws_clients": set(), "started_at": time.time(),
                  "requests": 0, "tokens_generated": 0, "last_request": None,
                  "last_telemetry": tele.snapshot(), "gen_sem": asyncio.Semaphore(1)})
    devs = hardware.vulkan_devices(engine_mod.VENDOR_DIR)
    STATE["vram_total_mib"] = devs[0]["vram_total_mib"] if devs else None
    STATE["vulkan_devices"] = devs
    if os.path.exists(engine_mod.model_path()):
        try:
            brain.load()
        except Exception as e:  # noqa: BLE001
            log_event("error", "brain", f"inventory load failed: {e}")
    STATE["telemetry_task"] = asyncio.create_task(telemetry_loop())
    log_event("info", "server", "TITAN LAYER gateway ready on http://127.0.0.1:1234")
    try:
        yield
    finally:
        STATE["telemetry_task"].cancel()
        try:
            eng.stop()
        except Exception:  # noqa: BLE001
            pass
        # Clean shutdown: no orphan llama-server may outlive the gateway.
        try:
            engine_mod.kill_orphan_llama_servers(
                log=lambda n, d: log_event("info", "engine", f"{n} {d}"))
        except Exception:  # noqa: BLE001
            pass
        tele.stop()


app = FastAPI(title="TITAN LAYER", version="1.0", lifespan=lifespan)


# ---------------------------------------------------------------------------
# status
# ---------------------------------------------------------------------------

def build_status(light: bool = False) -> dict:
    eng = get_engine()
    brain: Brain = STATE["brain"]
    tele = STATE["last_telemetry"] or STATE["telemetry"].snapshot()
    st = {
        "app": "TITAN LAYER",
        "version": "1.0.0",
        "model_file": engine_mod.model_path(),
        "model_present": os.path.exists(engine_mod.model_path()),
        "engine": eng.status(),
        "telemetry": tele,
        "hardware": {
            "cpu": hardware.cpu_info(),
            "disk": hardware.disk_info("C"),
            "vram_total_mib": STATE.get("vram_total_mib"),
        },
        "requests": STATE.get("requests", 0),
        "tokens_generated": STATE.get("tokens_generated", 0),
        "last_request": STATE.get("last_request"),
        "config": eng.cfg.to_dict(),
        "lab": {k: v for k, v in STATE["lab"].state.items() if k != "steps"} if "lab" in STATE else {},
        "brain": {"loaded": brain.loaded,
                  "bytes": brain.meta.get("bytes") if brain.loaded else 0,
                  "totals": getattr(brain, "placement", {}).get("totals", {})},
        "uptime_s": round(time.time() - STATE["started_at"], 1),
    }
    if not light:
        st["brain_state"] = brain.state(tele)
    return st


@app.get("/api/status")
async def api_status():
    return build_status()


@app.get("/api/hardware")
async def api_hardware():
    return {
        "cpu": hardware.cpu_info(),
        "ram": hardware.available_ram(),
        "disk": hardware.disk_info("C"),
        "nvme": hardware.nvme_info(),
        "vulkan": hardware.vulkan_devices(engine_mod.VENDOR_DIR),
        "telemetry": STATE["telemetry"].snapshot(),
        "counters": STATE["telemetry"].counter_status,
    }


@app.get("/health")
async def health():
    eng = get_engine()
    return {"status": "ok", "engine": eng.state, "model_loaded": eng.ready,
            "model_present": os.path.exists(engine_mod.model_path())}


@app.get("/status")
async def status():
    return build_status(light=True)


@app.get("/metrics")
async def metrics():
    eng = get_engine()
    tele = STATE["telemetry"].snapshot()
    lines = [
        "# HELP titan_tokens_generated_total Tokens produced by the local model",
        "# TYPE titan_tokens_generated_total counter",
        f"titan_tokens_generated_total {STATE.get('tokens_generated', 0)}",
        "# HELP titan_requests_total Chat/completion requests served",
        "# TYPE titan_requests_total counter",
        f"titan_requests_total {STATE.get('requests', 0)}",
        "# HELP titan_decode_tps Last measured decode throughput",
        "# TYPE titan_decode_tps gauge",
        f"titan_decode_tps {STATE.get('last_decode_tps', 0) or 0}",
        "# HELP titan_vram_dedicated_bytes Dedicated GPU memory in use (system wide)",
        "# TYPE titan_vram_dedicated_bytes gauge",
        f"titan_vram_dedicated_bytes {tele['vram_dedicated_bytes']}",
        "# HELP titan_ram_available_bytes Available physical memory",
        "# TYPE titan_ram_available_bytes gauge",
        f"titan_ram_available_bytes {tele['ram_available_bytes']}",
        "# HELP titan_disk_read_bytes_per_second Measured NVMe read throughput",
        "# TYPE titan_disk_read_bytes_per_second gauge",
        f"titan_disk_read_bytes_per_second {tele['disk_read_bps']:.0f}",
        "# HELP titan_engine_ready Whether llama-server is loaded",
        "# TYPE titan_engine_ready gauge",
        f"titan_engine_ready {1 if eng.ready else 0}",
    ]
    return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")


# ---------------------------------------------------------------------------
# engine control
# ---------------------------------------------------------------------------

@app.post("/api/engine/load")
async def api_engine_load(req: Request):
    body = await req.json() if req.headers.get("content-length") else {}
    cfg = default_config()
    incoming = body.get("config") or {}
    profile = body.get("profile")
    if profile:
        lab = STATE["lab"]
        row = lab.db.best_config(profile.upper())
        if row:
            incoming = json.loads(row["json"])
    for k, v in incoming.items():
        if hasattr(cfg, k):
            setattr(cfg, k, v)
    if "ctx_size" in body:
        cfg.ctx_size = int(body["ctx_size"])
    cfg = _apply_model_overrides(cfg)
    try:
        res = get_engine().start(cfg)
    except engine_mod.EngineError as e:
        raise HTTPException(status_code=400, detail=str(e))
    brain: Brain = STATE["brain"]
    if not brain.loaded and os.path.exists(engine_mod.model_path()):
        try:
            brain.load()
        except Exception as e:  # noqa: BLE001
            log_event("error", "brain", f"inventory load failed: {e}")
    if brain.loaded:
        brain.apply_placement(cfg)
        _warm_full_after_load()
    return {"ok": True, "result": res, "config": cfg.to_dict()}


@app.post("/api/engine/stop")
async def api_engine_stop():
    return get_engine().stop()


@app.post("/api/engine/restart")
async def api_engine_restart(req: Request):
    body = await req.json() if req.headers.get("content-length") else {}
    cfg = get_engine().cfg
    for k, v in (body.get("config") or {}).items():
        if hasattr(cfg, k):
            setattr(cfg, k, v)
    cfg = _apply_model_overrides(cfg)
    res = get_engine().restart(cfg)
    brain: Brain = STATE["brain"]
    if brain.loaded:
        brain.apply_placement(cfg)
        _warm_full_after_load()
    return {"ok": True, "result": res}


@app.get("/api/logs")
async def api_logs(lines: int = 200):
    eng = get_engine()
    if not eng.log_path or not os.path.exists(eng.log_path):
        return {"lines": []}
    with open(eng.log_path, "r", encoding="utf-8", errors="replace") as f:
        data = f.readlines()
    return {"file": eng.log_path, "lines": [l.rstrip() for l in data[-lines:]]}


@app.get("/api/events")
async def api_events(limit: int = 300):
    lab = STATE["lab"]
    return {"events": lab.db.rows("events", limit)}


# ---------------------------------------------------------------------------
# model / brain
# ---------------------------------------------------------------------------

def _arch_report_path() -> str | None:
    """Find the arch report for the active model (split-aware)."""
    active = engine_mod.model_path()
    base = os.path.splitext(os.path.basename(active))[0]
    candidates = [os.path.join(engine_mod.REPACK_DIR, base + ".arch.json")]
    # split shard: ...-00001-of-00002 -> base name without shard suffix
    m = re.sub(r"-\d{5}-of-\d{5}$", "", base)
    if m != base:
        candidates.append(os.path.join(engine_mod.REPACK_DIR, m + ".arch.json"))
    # legacy fallback
    candidates.append(os.path.join(engine_mod.REPACK_DIR, f"{engine_mod.MODEL_NAME}.arch.json"))
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


@app.get("/api/model/info")
async def api_model_info():
    brain: Brain = STATE["brain"]
    report = None
    inv = _arch_report_path()
    if inv:
        try:
            with open(inv, "r", encoding="utf-8") as f:
                report = json.load(f)
        except Exception:  # noqa: BLE001
            report = None
    active = _active_model_name()
    return {
        "loaded": brain.loaded,
        "meta": brain.meta,
        "arch": report,
        "active": active,
        "model_file": engine_mod.model_path(),
    }


@app.get("/api/brain")
async def api_brain():
    brain: Brain = STATE["brain"]
    return brain.state(STATE["telemetry"].snapshot())


@app.get("/api/brain/layer/{idx}")
async def api_brain_layer(idx: int):
    return STATE["brain"].layer_detail(idx)


@app.post("/api/brain/warm")
async def api_brain_warm(req: Request):
    body = await req.json() if req.headers.get("content-length") else {}
    return STATE["brain"].warm(fraction=float(body.get("fraction", 1.0)))


@app.post("/api/brain/cancel")
async def api_brain_cancel():
    return STATE["brain"].cancel_warm()


@app.post("/api/brain/probe-experts")
async def api_brain_probe():
    return STATE["brain"].probe_expert_reads()


@app.get("/api/brain/export")
async def api_brain_export():
    brain: Brain = STATE["brain"]
    with brain.lock:
        rows = [{"name": t.name, "layer": t.layer, "role": t.role, "tier": t.tier,
                 "bytes": t.bytes, "type": t.ggml_type, "dims": t.dims,
                 "offset": t.offset, "experts": t.experts,
                 "expert_stride": t.expert_stride} for t in brain.tensors]
    return {"tensors": rows, "meta": brain.meta}


# ---------------------------------------------------------------------------
# lab
# ---------------------------------------------------------------------------

@app.get("/api/lab/state")
async def api_lab_state():
    lab: lab_mod.Lab = STATE["lab"]
    return lab.state


@app.post("/api/lab/start")
async def api_lab_start(req: Request):
    body = await req.json() if req.headers.get("content-length") else {}
    lab: lab_mod.Lab = STATE["lab"]
    cfg = get_engine().cfg
    for k, v in (body.get("config") or {}).items():
        if hasattr(cfg, k):
            setattr(cfg, k, v)
    ctx = int(body.get("ctx", 8192))
    budget = float(body.get("budget_s", 5400))
    return lab.start_search(cfg, ctx=ctx, budget_s=budget)


@app.post("/api/lab/stop")
async def api_lab_stop():
    return STATE["lab"].stop_search()


@app.get("/api/lab/runs")
async def api_lab_runs(limit: int = 500):
    lab: lab_mod.Lab = STATE["lab"]
    return {"runs": lab.db.rows("runs", limit), "experiments": lab.db.rows("experiments", 100),
            "configs": lab.db.rows("configs", 100)}


@app.get("/api/lab/export.json")
async def api_lab_export_json():
    return Response(STATE["lab"].export_json(), media_type="application/json",
                    headers={"Content-Disposition": "attachment; filename=titan-benchmarks.json"})


@app.get("/api/lab/export.csv")
async def api_lab_export_csv():
    return Response(STATE["lab"].export_csv(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=titan-benchmarks.csv"})


@app.get("/api/configs")
async def api_configs():
    out = []
    if os.path.isdir(CONFIG_DIR):
        for name in sorted(os.listdir(CONFIG_DIR)):
            if name.endswith(".json"):
                try:
                    with open(os.path.join(CONFIG_DIR, name), "r", encoding="utf-8") as f:
                        out.append({"file": name, "config": json.load(f)})
                except Exception:  # noqa: BLE001
                    pass
    return {"configs": out, "saved": STATE["lab"].db.rows("configs", 100)}


@app.post("/api/configs/save")
async def api_configs_save(req: Request):
    body = await req.json()
    name = str(body.get("name") or "custom").replace("/", "_").replace("\\", "_")
    cfg = body.get("config") or {}
    profile = str(body.get("profile") or "CUSTOM")
    os.makedirs(CONFIG_DIR, exist_ok=True)
    path = os.path.join(CONFIG_DIR, f"{name}.json")
    doc = {"name": name, "profile": profile, "created_at": time.time(), "server": cfg}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2)
    score = float(body.get("score") or 0.0)
    STATE["lab"].db.save_config(name, profile, cfg, score, "user")
    return {"ok": True, "path": path}


@app.post("/api/context/start")
async def api_context_start(req: Request):
    body = await req.json() if req.headers.get("content-length") else {}
    levels = body.get("levels") or [4096, 8192, 16384, 32768, 49152, 65536, 81920, 100000]
    cfg = get_engine().cfg
    for k, v in (body.get("config") or {}).items():
        if hasattr(cfg, k):
            setattr(cfg, k, v)
    cfg.ctx_size = max(levels)
    return STATE["lab"].start_context_ladder(cfg, levels)


@app.post("/api/context/custom")
async def api_context_custom(req: Request):
    """Load the model at a custom context size (user-requested feature)."""
    body = await req.json() if req.headers.get("content-length") else {}
    ctx_size = body.get("ctx_size")
    if ctx_size is None or not isinstance(ctx_size, int) or ctx_size < 1024:
        raise HTTPException(400, "ctx_size must be an integer >= 1024")
    if ctx_size > 131072:
        raise HTTPException(400, "ctx_size must be <= 131072")
    cfg = get_engine().cfg
    for k, v in (body.get("config") or {}).items():
        if hasattr(cfg, k):
            setattr(cfg, k, v)
    cfg.ctx_size = ctx_size
    # Save to DB for history
    from titan_layer.lab import LabState
    STATE["lab"].db.save_config("custom", "CUSTOM", cfg.to_dict(), 0.0, "user")
    return STATE["lab"].start_context_ladder(cfg, [ctx_size])


@app.get("/api/context/state")
async def api_context_state():
    return STATE["lab"].ctx_state


@app.post("/api/context/stop")
async def api_context_stop():
    return STATE["lab"].stop_context_ladder()


# ---------------------------------------------------------------------------
# Model management: list, switch, delete, download with live progress
# ---------------------------------------------------------------------------

MODELS_DIR = os.path.join(ROOT, "models", "titan")
ACTIVE_MODEL_FILE = os.path.join(MODELS_DIR, "active-model.txt")

# Downloadable models: friendly metadata + the script that fetches them.
MODEL_CATALOG: dict[str, dict] = {
    "qwen4-35b-a3b-ud-q4_k_m": {
        "label": "Qwen4-35B-A3B UD-Q4_K_M",
        "script": "scripts/download_qwen4_q4kms.ps1",
        "prefix": "Qwen4-35B-A3B-UD-Q4_K_M",
        "total_bytes": 35_200_000_000,
    },
    "qwen4-35b-a3b-ud-q5_k_m": {
        "label": "Qwen4-35B-A3B UD-Q5_K_M",
        "script": "scripts/download_qwen4_q5kms.ps1",
        "prefix": "Qwen4-35B-A3B-UD-Q5_K_M",
        "total_bytes": 42_400_000_000,
    },
    "qwen3.5-35b-a3b-mtp-q4_k_m": {
        "label": "Qwen3.5-35B-A3B MTP Q4_K_M",
        "script": "scripts/download_mtp_gguf.ps1",
        "prefix": "qwen3.5-35b-a3b-mtp",
        "total_bytes": 22_000_000_000,
    },
}

# Runtime state for in-flight downloads: key -> {proc, started_at, ...}
DOWNLOADS: dict[str, dict] = {}


def _fmt_bytes(n: float) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{int(n)} B" if unit == "B" else f"{n:.2f} {unit}"
        n /= 1024.0
    return f"{n:.2f} TB"


def _download_error_tail(key: str) -> str | None:
    """Return the last meaningful line from a detached download log, if any."""
    for suffix in (".log.err", ".log"):
        path = os.path.join(ROOT, "data", "logs", f"download-{key}{suffix}")
        if not os.path.isfile(path):
            continue
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                lines = [ln.strip() for ln in f if ln.strip()]
        except OSError:
            continue
        if lines:
            return lines[-1][:300]
    return None


def _models_on_disk(prefix: str | None = None) -> list[dict]:
    """Return GGUF files in the models dir, optionally filtered by prefix."""
    out: list[dict] = []
    if not os.path.isdir(MODELS_DIR):
        return out
    lp = (prefix or "").lower()
    for name in os.listdir(MODELS_DIR):
        low = name.lower()
        if not low.endswith(".gguf") and not low.endswith(".gguf.part"):
            continue
        if lp and not low.startswith(lp):
            continue
        path = os.path.join(MODELS_DIR, name)
        try:
            size = os.path.getsize(path)
            mtime = os.path.getmtime(path)
        except OSError:
            size, mtime = 0, 0
        out.append({
            "name": name,
            "bytes": size,
            "size_human": _fmt_bytes(size),
            "partial": low.endswith(".part"),
            "modified_at": mtime,
            "modified_human": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mtime)) if mtime else "-",
        })
    out.sort(key=lambda m: m["name"])
    return out


def _prefix_bytes(prefix: str) -> int:
    return sum(m["bytes"] for m in _models_on_disk(prefix))


def _active_model_name() -> str:
    try:
        return os.path.basename(engine_mod.model_path())
    except Exception:  # noqa: BLE001
        return engine_mod.MODEL_NAME + ".gguf"


@app.get("/api/models/list")
async def api_models_list():
    """List installed GGUFs and the currently active one."""
    models = _models_on_disk()
    active = _active_model_name()
    for m in models:
        m["active"] = (m["name"] == active)
    return {"models": models, "active": active, "dir": MODELS_DIR}


@app.get("/api/models/catalog")
async def api_models_catalog():
    """List downloadable models with disk-space estimate."""
    free = 0
    try:
        letter = os.path.splitdrive(MODELS_DIR)[0].rstrip(":") or "C"
        free = hardware.disk_info(letter).get("free_bytes", 0)
    except Exception:  # noqa: BLE001
        pass
    items = []
    for key, meta in MODEL_CATALOG.items():
        have = _prefix_bytes(meta["prefix"])
        items.append({
            "key": key,
            "label": meta["label"],
            "total_bytes": meta["total_bytes"],
            "total_human": _fmt_bytes(meta["total_bytes"]),
            "have_bytes": have,
            "installed": have >= int(meta["total_bytes"] * 0.98),
        })
    return {"catalog": items, "free_bytes": free, "free_human": _fmt_bytes(free)}


@app.post("/api/models/switch")
async def api_models_switch(payload: dict):
    """Select which installed GGUF the engine loads next."""
    name = (payload or {}).get("name", "")
    if not name:
        raise HTTPException(400, "model name required")
    path = os.path.join(MODELS_DIR, name)
    if not os.path.isfile(path):
        raise HTTPException(404, f"model file not found: {name}")
    if not name.lower().endswith(".gguf"):
        raise HTTPException(400, "only .gguf files can be activated")
    try:
        os.makedirs(MODELS_DIR, exist_ok=True)
        with open(ACTIVE_MODEL_FILE, "w", encoding="utf-8") as f:
            f.write(name)
    except OSError as e:
        raise HTTPException(500, f"failed to persist selection: {e}")
    log_event("info", "model", f"Active model set to {name}")
    return {
        "status": "ok",
        "active": name,
        "needs_reload": True,
        "message": "Active model updated. Reload the engine to apply.",
    }


@app.post("/api/models/delete")
async def api_models_delete(payload: dict):
    """Delete an installed GGUF (refuses to delete the active model)."""
    name = (payload or {}).get("name", "")
    if not name:
        raise HTTPException(400, "model name required")
    if name == _active_model_name():
        raise HTTPException(400, "cannot delete the active model; switch to another first")
    path = os.path.join(MODELS_DIR, name)
    if not os.path.isfile(path):
        raise HTTPException(404, f"model file not found: {name}")
    try:
        os.remove(path)
    except OSError as e:
        raise HTTPException(500, f"failed to delete: {e}")
    log_event("info", "model", f"Deleted {name}")
    return {"status": "deleted", "name": name}


@app.post("/api/models/download")
async def api_models_download(payload: dict):
    """Start downloading a catalog model in the background."""
    key = (payload or {}).get("model", "")
    meta = MODEL_CATALOG.get(key)
    if not meta:
        raise HTTPException(404, f"unknown model: {key}")

    state = DOWNLOADS.get(key)
    if state:
        have = _prefix_bytes(meta["prefix"])
        stalled = have == 0 and (time.time() - state["started_at"]) > 20
        if have < int(meta["total_bytes"] * 0.98) and not stalled:
            raise HTTPException(400, f"already downloading: {key}")

    script = os.path.join(ROOT, meta["script"])
    if not os.path.isfile(script):
        raise HTTPException(404, f"download script missing: {meta['script']}")

    env = os.environ.copy()
    env["TITAN_AUTO"] = "1"  # let scripts run without interactive prompts
    log_path = os.path.join(ROOT, "data", "logs", f"download-{key}.log")
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    # Launch detached so the transfer survives a dashboard/exe restart.
    inner = (
        "Start-Process -FilePath powershell -WindowStyle Hidden "
        f"-ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File','\"{script}\"') "
        f"-RedirectStandardOutput '{log_path}' -RedirectStandardError '{log_path}.err'"
    )
    try:
        proc = await asyncio.create_subprocess_exec(
            "powershell", "-NoProfile", "-Command", inner,
            cwd=ROOT,
            env=env,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, f"failed to start download: {e}")

    now = time.time()
    DOWNLOADS[key] = {
        "proc": proc,
        "started_at": now,
        "last_ts": now,
        "last_bytes": _prefix_bytes(meta["prefix"]),
        "speed_bps": 0.0,
        "error": None,
    }
    log_event("info", "download", f"Started {meta['label']}")
    return {"status": "started", "model": key, "label": meta["label"]}


@app.get("/api/models/progress/{key}")
async def api_models_progress(key: str):
    """Live progress for a download, measured from bytes on disk."""
    meta = MODEL_CATALOG.get(key)
    if not meta:
        raise HTTPException(404, f"unknown model: {key}")

    have = _prefix_bytes(meta["prefix"])
    total = meta["total_bytes"]
    state = DOWNLOADS.get(key)

    status = "idle"
    speed = 0.0
    error = None
    now = time.time()
    if state:
        dt = now - state["last_ts"]
        if dt >= 0.5:
            delta = have - state["last_bytes"]
            inst = max(0.0, delta / dt) if dt > 0 else 0.0
            # exponential smoothing so the number is readable
            state["speed_bps"] = (state["speed_bps"] * 0.6 + inst * 0.4) if state["speed_bps"] else inst
            state["last_ts"] = now
            state["last_bytes"] = have
        speed = state["speed_bps"]
        if have >= int(total * 0.98):
            status = "complete"
        elif have == 0 and (now - state["started_at"]) > 20:
            status = "failed"
            error = _download_error_tail(key) or "no bytes received"
        else:
            status = "downloading"
    else:
        # No live session (fresh server or detached transfer): infer from disk.
        if have >= int(total * 0.98):
            status = "complete"
        elif have > 0:
            status = "paused"

    pct = min(100.0, (have / total * 100.0)) if total else 0.0
    eta = None
    if status == "downloading" and speed > 1 and total > have:
        eta = (total - have) / speed

    return {
        "model": key,
        "label": meta["label"],
        "status": status,
        "progress": round(pct, 2),
        "have_bytes": have,
        "have_human": _fmt_bytes(have),
        "total_bytes": total,
        "total_human": _fmt_bytes(total),
        "speed_bps": speed,
        "speed_human": (_fmt_bytes(speed) + "/s") if speed > 0 else "0 B/s",
        "eta_seconds": eta,
        "eta_human": (f"{int(eta // 60)}m {int(eta % 60)}s" if eta else "-"),
        "error": error,
    }


# ---------------------------------------------------------------------------
# OpenAI compatible surface
# ---------------------------------------------------------------------------

def _model_card() -> dict:
    return {
        "id": engine_mod.MODEL_ID,
        "object": "model",
        "created": int(STATE.get("started_at", time.time())),
        "owned_by": "titan-layer",
        "permission": [],
        "root": engine_mod.MODEL_ID,
        "parent": None,
        "context_length": get_engine().cfg.ctx_size,
    }


@app.get("/v1/models")
async def v1_models():
    return {"object": "list", "data": [_model_card()]}


@app.get("/v1/models/{model_id}")
async def v1_model(model_id: str):
    if model_id not in (engine_mod.MODEL_ID, "titan", "local-model"):
        raise HTTPException(404, "model not found")
    return _model_card()


def _need_engine() -> engine_mod.Engine:
    eng = get_engine()
    if not eng.ready:
        raise HTTPException(503, "model not loaded: POST /api/engine/load first")
    return eng


async def _proxy_stream(path: str, payload: dict, kind: str):
    eng = _need_engine()
    sem: asyncio.Semaphore = STATE["gen_sem"]
    await sem.acquire()
    url = f"http://{eng.cfg.host}:{eng.cfg.port}{path}"
    client = httpx.AsyncClient(timeout=httpx.Timeout(connect=10, read=None, write=30, pool=30))

    # Open the upstream response before committing to a 200 SSE response so that
    # a context overflow (or any upstream 4xx/5xx) reaches the client as a real
    # HTTP error instead of an SSE stream that stops without finish_reason.
    try:
        request = client.build_request("POST", url, json=payload)
        response = await client.send(request, stream=True)
    except Exception as e:  # noqa: BLE001
        await client.aclose()
        sem.release()
        raise HTTPException(status_code=502, detail=f"upstream unreachable: {e}")

    if response.status_code >= 400:
        body = await response.aread()
        await response.aclose()
        await client.aclose()
        sem.release()
        text = body.decode("utf-8", "replace")
        try:
            payload_out = json.loads(text)
        except Exception:  # noqa: BLE001
            payload_out = {"error": {"message": text[:2000], "type": "upstream_error"}}
        if not isinstance(payload_out.get("error"), dict):
            payload_out["error"] = {"message": str(payload_out.get("error"))}
        payload_out["error"].setdefault("type", "upstream_error")
        payload_out["error"]["code"] = response.status_code
        log_event("error", "proxy", f"{path} -> HTTP {response.status_code}: {text[:300]}")
        return JSONResponse(payload_out, status_code=response.status_code)

    STATE["requests"] = STATE.get("requests", 0) + 1

    async def guard():
        try:
            final_timings = None
            buffer = b""
            async for chunk in response.aiter_raw():
                yield chunk
                buffer += chunk
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    line = line.strip()
                    if line.startswith(b"data: ") and line != b"data: [DONE]":
                        try:
                            obj = json.loads(line[6:])
                            t = obj.get("timings") or (obj.get("choices") or [{}])[0].get("timings")
                            if t:
                                final_timings = t
                            usage = obj.get("usage")
                            if usage and usage.get("completion_tokens") is not None:
                                STATE["tokens_generated"] = STATE.get("tokens_generated", 0) + int(usage["completion_tokens"])
                        except Exception:  # noqa: BLE001
                            pass
            if final_timings:
                STATE["last_decode_tps"] = final_timings.get("predicted_per_second")
                STATE["last_request"] = {"kind": kind, "timings": final_timings, "ts": time.time()}
                STATE["brain"].record_tokens(int(final_timings.get("predicted_n") or 0)
                                             + int(final_timings.get("prompt_n") or 0) // 8)
        finally:
            await response.aclose()
            await client.aclose()
            sem.release()

    return StreamingResponse(guard(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/v1/chat/completions")
async def v1_chat(req: Request):
    payload = await req.json()
    payload["model"] = payload.get("model") or engine_mod.MODEL_ID
    if payload.get("stream"):
        return await _proxy_stream("/v1/chat/completions", payload, "chat")
    eng = _need_engine()
    sem: asyncio.Semaphore = STATE["gen_sem"]
    async with sem:
        STATE["requests"] = STATE.get("requests", 0) + 1
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=10, read=None, write=30, pool=30)) as c:
            r = await c.post(f"http://{eng.cfg.host}:{eng.cfg.port}/v1/chat/completions", json=payload)
            data = r.json()
            usage = data.get("usage") or {}
            STATE["tokens_generated"] = STATE.get("tokens_generated", 0) + int(usage.get("completion_tokens") or 0)
            t = data.get("timings")
            if t:
                STATE["last_decode_tps"] = t.get("predicted_per_second")
                STATE["last_request"] = {"kind": "chat", "timings": t, "ts": time.time()}
                STATE["brain"].record_tokens(int(t.get("predicted_n") or 0))
            return JSONResponse(data, status_code=r.status_code)


@app.post("/v1/completions")
async def v1_completions(req: Request):
    payload = await req.json()
    payload["model"] = payload.get("model") or engine_mod.MODEL_ID
    if payload.get("stream"):
        return await _proxy_stream("/v1/completions", payload, "completion")
    eng = _need_engine()
    sem: asyncio.Semaphore = STATE["gen_sem"]
    async with sem:
        STATE["requests"] = STATE.get("requests", 0) + 1
        async with httpx.AsyncClient(timeout=httpx.Timeout(connect=10, read=None, write=30, pool=30)) as c:
            r = await c.post(f"http://{eng.cfg.host}:{eng.cfg.port}/v1/completions", json=payload)
            data = r.json()
            t = data.get("timings")
            if t:
                STATE["last_decode_tps"] = t.get("predicted_per_second")
                STATE["last_request"] = {"kind": "completion", "timings": t, "ts": time.time()}
                STATE["brain"].record_tokens(int(t.get("predicted_n") or 0))
            return JSONResponse(data, status_code=r.status_code)


@app.post("/v1/tokenize")
async def v1_tokenize(req: Request):
    eng = _need_engine()
    body = await req.json()
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(f"http://{eng.cfg.host}:{eng.cfg.port}/tokenize", json=body)
        return JSONResponse(r.json(), status_code=r.status_code)


# ---------------------------------------------------------------------------
# websocket telemetry
# ---------------------------------------------------------------------------

@app.websocket("/ws/telemetry")
async def ws_telemetry(ws: WebSocket):
    await ws.accept()
    STATE["ws_clients"].add(ws)
    try:
        await ws.send_text(json.dumps({"type": "hello", "data": build_status(light=True)}))
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001
        pass
    finally:
        STATE["ws_clients"].discard(ws)


# ---------------------------------------------------------------------------
# static dashboard
# ---------------------------------------------------------------------------

def mount_web(app: FastAPI) -> None:
    if os.path.isdir(WEB_DIST):
        app.mount("/assets", StaticFiles(directory=os.path.join(WEB_DIST, "assets")), name="assets")

        @app.get("/")
        async def index():
            return FileResponse(os.path.join(WEB_DIST, "index.html"))

        @app.get("/{path:path}")
        async def spa(path: str):
            if path.startswith(("api/", "v1/", "ws/")):
                raise HTTPException(404)
            full = os.path.join(WEB_DIST, path)
            if os.path.isfile(full):
                return FileResponse(full)
            return FileResponse(os.path.join(WEB_DIST, "index.html"))


mount_web(app)
