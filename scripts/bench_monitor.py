#!/usr/bin/env python3
"""
TITAN LAYER - bench monitor for the phone.

A stdlib-only HTTP server for the phone:
  * STATUS tab  benchmark + download state, with the loud alarm
  * CHAT tab    live OpenCode session, send prompts, approve permissions
  * PC tab      CPU/RAM/VRAM gauges, live screen, click/type/keys, windows

Read-only bench data is open on the LAN; chat, screen and every control
action need the code from data/bench/monitor.key (?k=... or X-Titan-Key).

The page arms an alarm with one tap (that tap is what lets the phone play
audio later).  It then polls every 4 s and sounds the siren when the run
FINISHES, FAILS, or the runner dies (stale heartbeat).

Nothing here touches the benchmark; it only reads files under data/bench,
models/titan and the Windows network stack.

Usage:
    python scripts/bench_monitor.py --port 8787
"""
from __future__ import annotations

import io
import ipaddress
import json
import math
import os
import re
import secrets
import socket
import struct
import sys
import threading
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import monitor_chat as chat  # noqa: E402
import monitor_pc as pc  # noqa: E402
OUT = os.path.join(ROOT, "data", "bench")
MODELS = os.path.join(ROOT, "models", "titan")
PORT = 8787
STALE_AFTER = 120.0          # no heartbeat for 2 min => runner stopped
ALARM_DELAY_S = 300          # the page waits 5 min before sounding the siren

# Exact shard payloads of the overnight model, taken from the GGUF headers.
# Used only to show a percentage/ETA while the files are still growing.
EXPECTED_SHARDS = {
    "Qwen4-35B-A3B-Uncensored-AD-IQ2_XS-00001-of-00002.gguf": 12_709_689_632,
    "Qwen4-35B-A3B-Uncensored-AD-IQ2_XS-00002-of-00002.gguf": 11_520_258_240,
    # Phase4Q ISTA GSQ-RCO IQ2_S on D:\models (shard2 = byte-identical UD PLE copy).
    "Qwen4-35B-A3B-GSQ-RCO-IQ2_S-00001-of-00002.gguf": 13_386_391_840,
    "Qwen4-35B-A3B-GSQ-RCO-IQ2_S-00002-of-00002.gguf": 11_520_258_240,
}
MODEL_PREFIX = "Qwen4-35B-A3B"

_LOCK = threading.Lock()
_SPEED: list[tuple[float, int]] = []
_CACHE: dict = {"shards": {}, "lan": None, "alarm": None}
START = time.time()


def _now() -> float:
    return time.time()


def _read_text(path: str, limit: int = 2_000_000) -> str | None:
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - limit))
            raw = f.read()
            if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
                return raw.decode("utf-16", "replace")
            return raw.decode("utf-8-sig", "replace")
    except OSError:
        return None


def _mtime(path: str) -> float | None:
    try:
        return os.path.getmtime(path)
    except OSError:
        return None


def lan_ip() -> str | None:
    """Best-effort LAN address of the interface the phone will reach."""
    with _LOCK:
        if _CACHE["lan"]:
            return _CACHE["lan"]
    for target in ("8.8.8.8", "1.1.1.1"):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.2)
            s.connect((target, 53))
            ip = s.getsockname()[0]
            s.close()
            if ip and not ip.startswith("127."):
                with _LOCK:
                    _CACHE["lan"] = ip
                return ip
        except OSError:
            pass
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return None


# ---------------------------------------------------------------------------
# model download progress
# ---------------------------------------------------------------------------

def _shards_present() -> list[dict]:
    out: list[dict] = []
    try:
        names = sorted(os.listdir(MODELS))
    except OSError:
        return out
    for name in names:
        if not name.lower().startswith(MODEL_PREFIX.lower()) or not name.lower().endswith(".gguf"):
            continue
        path = os.path.join(MODELS, name)
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        expected = EXPECTED_SHARDS.get(name)
        out.append({
            "name": name,
            "bytes": size,
            "expected": expected,
            "complete": bool(expected and size >= expected),
            "pct": round(100.0 * size / expected, 2) if expected else None,
        })
    # Phase4Q: ISTA GSQ files live on D:\models; shard1 grows in the hf cache
    # (D:\models\.cache\huggingface\download\*.incomplete) while downloading.
    dmodels = r"D:\models"
    for name, expected in EXPECTED_SHARDS.items():
        if "GSQ-RCO" not in name:
            continue
        try:
            size = os.path.getsize(os.path.join(dmodels, name))
        except OSError:
            size = 0
        if size == 0 and name.endswith("-00001-of-00002.gguf"):
            inc = 0
            for root, _dirs, files in os.walk(os.path.join(dmodels, ".cache", "huggingface", "download")):
                for fn in files:
                    if fn.endswith(".incomplete"):
                        try:
                            inc += os.path.getsize(os.path.join(root, fn))
                        except OSError:
                            pass
            size = inc
        out.append({
            "name": name,
            "bytes": size,
            "expected": expected,
            "complete": bool(expected and size >= expected),
            "pct": round(100.0 * size / expected, 2) if expected else None,
        })
    return out


def download_state() -> dict:
    shards = _shards_present()
    expected_total = sum(EXPECTED_SHARDS.values())
    have = 0
    complete_count = 0
    for s in shards:
        # a completed shard always counts in full even if a copy grew past it
        have += min(s["bytes"], s["expected"]) if s["expected"] else 0
        complete_count += 1 if s["complete"] else 0
    have = int(have)
    total = int(expected_total)
    now = _now()
    with _LOCK:
        _SPEED.append((now, have))
        while _SPEED and now - _SPEED[0][0] > 180:
            _SPEED.pop(0)
        speed = 0.0
        if len(_SPEED) >= 2:
            t0, b0 = _SPEED[0]
            dt = now - t0
            if dt > 3 and have >= b0:
                speed = (have - b0) / dt
    eta = (total - have) / speed if speed > 1e5 else None
    return {
        "have_bytes": have,
        "total_bytes": total,
        "pct": round(100.0 * have / total, 2) if total else 0.0,
        "speed_bps": round(speed),
        "eta_s": round(eta) if eta is not None else None,
        "complete": bool(total and have >= total * 0.999),
        "shards": shards,
        "shards_expected": len(EXPECTED_SHARDS),
        "shards_complete": complete_count,
    }


# ---------------------------------------------------------------------------
# runner state
# ---------------------------------------------------------------------------

def _heartbeat() -> dict | None:
    raw = _read_text(os.path.join(OUT, "heartbeat.json"), 200_000)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return None


def _rows(limit: int = 400) -> list[dict]:
    path = os.path.join(OUT, "benchmark_runs.jsonl")
    rows: list[dict] = []
    raw = _read_text(path, 4_000_000)
    if not raw:
        return rows
    for line in raw.splitlines()[-limit:]:
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


# Sidecar suites (engine32 / titan_engine / verify* / ...) each append their own
# JSONL under data/bench/<suite>/. The STATUS page merges the newest rows from
# the main matrix + the newest sidecar suite so live runs are actually visible.
SUITE_JSONL = (
    "../../phase4q/results/bench_ista32k.jsonl",
    "../../phase4q/results/bench_ista_needle256k.jsonl",
    "../../phase4q/results/bench_ista_needle102k.jsonl",
    "../../phase4q/results/bench_ista.jsonl",
    "../../phase4q/results/bench_phase0ad.jsonl",
    "../../phase3k/results/bench_iq3.jsonl",
    "../../phase3k/results/bench_iq2.jsonl",
    "abshift/abshift.jsonl",
    "../../phase2k/results/suite256.jsonl",
    "proc_tuning/proc_tuning.jsonl",
    "ncmoe_ladder/ncmoe_ladder.jsonl",
    "titan_engine/titan_engine.jsonl",
    "engine32/engine32.jsonl",
    "verify34/verify34.jsonl",
    "verify3/verify3.jsonl",
    "threads_ab/threads_ab.jsonl",
    "ab_sweep/ab_sweep.jsonl",
    "f16_ub256/f16_ub256.jsonl",
    "fast_suite/fast_suite.jsonl",
    "mtp256/mtp256.jsonl",
)


def _suite_rows(limit: int = 120) -> tuple[list[dict], str]:
    """Newest sidecar suite rows (by file mtime), normalised for display."""
    best_path, best_mtime = None, -1.0
    for rel in SUITE_JSONL:
        p = os.path.join(OUT, *rel.split("/"))
        try:
            mt = os.path.getmtime(p)
        except OSError:
            continue
        if mt > best_mtime:
            best_mtime, best_path = mt, p
    if not best_path:
        return [], ""
    name = os.path.relpath(best_path, OUT).replace("\\", "/")
    raw = _read_text(best_path, 4_000_000)
    if not raw:
        return [], name
    out: list[dict] = []
    for line in raw.splitlines()[-limit:]:
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if not isinstance(r, dict):
            continue
        # normalise the many suite schemas into one display shape
        pp = r.get("pp_tps", r.get("prefill_tps"))
        tg = r.get("tg_tps", r.get("decode_tps"))
        nf = r.get("needle_found")
        out.append({
            "suite": name,
            "run_key": r.get("run_key", ""),
            "config": r.get("config") or r.get("variant") or "",
            "cell": r.get("cell", ""),
            "ctx": r.get("ctx"),
            "kv": r.get("kv"),
            "mtp": r.get("mtp"),
            "p_min": r.get("p_min"),
            "ncmoe": r.get("ncmoe"),
            "ubatch": r.get("ubatch"),
            "backend_sampling": r.get("backend_sampling"),
            "moe_cache_mib": r.get("moe_cache_mib"),
            "pass_n": r.get("pass"),
            "workload": r.get("workload"),
            "pp": pp,
            "tg": tg,
            "ttft_s": r.get("ttft_s"),
            "accept_pct": r.get("accept_pct"),
            "peak_vram_gib": r.get("peak_vram_gib"),
            "peak_vram_ded_gib": r.get("peak_vram_ded_gib"),
            "peak_ram_gib": r.get("peak_ram_gib"),
            "pages_in_s": r.get("pages_in_s", r.get("pages_input_per_sec")),
            "disk_mbps": r.get("disk_mbps", r.get("disk_read_mbps")),
            "prompt_tokens": r.get("prompt_tokens"),
            "output_tokens": r.get("output_tokens"),
            "needle": ("%s/3" % nf) if nf is not None else "?",
            "needle_found": nf,
            "ok": bool(r.get("ok")),
            "stability": r.get("stability") or ("PASS" if r.get("ok") else "FAIL"),
            "error": (str(r.get("error"))[:200] if r.get("error") else None),
        })
    return out, name


def _tail(path: str, n: int = 22) -> list[str]:
    raw = _read_text(path, 60_000)
    if not raw:
        return []
    return [ln.rstrip() for ln in raw.splitlines()[-n:]]


def _phase4q_chain_state() -> dict | None:
    """Live Phase4Q watcher/bench chains log under phase4q/ and write no
    heartbeat while waiting for the GPU. Surface the newest chain log's last
    line as runner state when the classic heartbeat is stale."""
    base = os.path.join(ROOT, "phase4q")
    best_path, best_mtime = None, -1.0
    for fn in ("ISTA32K-CHAIN-LOG.md", "LOG32K.md", "ISTA-NEEDLE256-CHAIN-LOG.md", "NEEDLE256-LOG.md", "ISTA-NEEDLE-CHAIN-LOG.md", "NEEDLE-LOG.md", "ISTA-CHAIN-LOG.md", "PHASE0-CHAIN-LOG.md", "LOADTEST-LOG.md", "Q2-CHAIN-LOG.md", "LOG0.md", "LOG.md"):
        p = os.path.join(base, fn)
        try:
            mt = os.path.getmtime(p)
        except OSError:
            continue
        if mt > best_mtime:
            best_mtime, best_path = mt, p
    if not best_path:
        return None
    age = _now() - best_mtime
    if age > 600:
        return None
    lines = [ln.strip() for ln in _tail(best_path, 6) if ln.strip()]
    if not lines:
        return None
    last = lines[-1]
    if "CHAIN DONE" in last or "CHAIN COMPLETE" in last:
        return None
    waiting = ("Waiting" in last) or ("still waiting" in last)
    return {
        "state": "running",
        "stage": "phase4q-waiting" if waiting else "phase4q-chain",
        "detail": last[:220],
        "age_s": round(age, 1),
        "log": os.path.basename(best_path),
    }


def runner_state() -> dict:
    hb = _heartbeat()
    done_m = _mtime(os.path.join(OUT, "AUTO_DONE.txt"))
    fail_m = _mtime(os.path.join(OUT, "AUTO_FAILED.txt"))
    age = (_now() - float(hb.get("ts") or 0)) if hb else None
    stage = (hb or {}).get("stage") or "idle"
    step_age = (_now() - float((hb or {}).get("step_ts") or 0)) if hb else None

    # A live heartbeat always wins over an old failure marker: the watchdog
    # retries a crashed attempt, and while it retries the page must not keep
    # screaming FAILED (that would ring the 5-minute siren mid-run).
    fresh = age is not None and age <= STALE_AFTER

    if done_m:
        state = "finished"
    elif fresh and stage in ("wait-model", "wait_model"):
        state = "waiting"
    elif fresh:
        state = "running"
    elif fail_m:
        state = "failed"
    elif hb is None:
        state = "idle"
    else:
        state = "stalled"
    detail = (hb or {}).get("detail") or ""
    if not fresh and not done_m:
        chain = _phase4q_chain_state()
        if chain:
            state = chain["state"]
            stage = chain["stage"]
            detail = chain["detail"]
            age = chain["age_s"]
            step_age = chain["age_s"]
    return {
        "state": state,
        "stage": stage,
        "detail": detail,
        "pid": (hb or {}).get("pid"),
        "heartbeat_age_s": round(age, 1) if age is not None else None,
        "step_age_s": round(step_age, 1) if step_age is not None else None,
        "finished_at": done_m,
        "failed_at": fail_m,
        "stale_after_s": STALE_AFTER,
    }


def _best(rows: list[dict]) -> dict | None:
    ok = [r for r in rows if r.get("stability") == "PASS" and (r.get("decode_tps") or 0) > 0]
    real = [r for r in ok if (r.get("n_predict") or 0) >= 256]
    pool = real or ok
    if not pool:
        return None

    def score(r):
        return (r.get("decode_tps") or 0) * ((r.get("ctx") or 51200) / 51200.0) ** 0.35

    b = max(pool, key=score)
    return {k: b.get(k) for k in ("ctx", "kv", "mtp", "workload", "prefill_tps", "decode_tps",
                                  "peak_vram_gib", "needle_found", "ncmoe", "stability")}


def _live_log() -> dict:
    """Newest active suite log under data/bench/*/ (*.log), for the live tail."""
    try:
        cands = []
        for root, _dirs, files in os.walk(OUT):
            if "archive" in root.lower():
                continue
            for fn in files:
                if fn.endswith(".log") and not fn.startswith("monitor") and fn != "bench.log":
                    p = os.path.join(root, fn)
                    try:
                        cands.append((os.path.getmtime(p), p))
                    except OSError:
                        pass
        for fn in ("ISTA32K-CHAIN-LOG.md", "LOG32K.md", "ISTA-NEEDLE256-CHAIN-LOG.md", "NEEDLE256-LOG.md", "ISTA-NEEDLE-CHAIN-LOG.md", "NEEDLE-LOG.md", "ISTA-CHAIN-LOG.md", "PHASE0-CHAIN-LOG.md", "LOADTEST-LOG.md", "Q2-CHAIN-LOG.md", "LOG0.md", "LOG.md"):
            p = os.path.join(ROOT, "phase4q", fn)
            try:
                cands.append((os.path.getmtime(p), p))
            except OSError:
                pass
        if not cands:
            return {"name": "", "lines": []}
        cands.sort(reverse=True)
        path = cands[0][1]
        name = os.path.relpath(path, OUT).replace("\\", "/")
        return {"name": name, "lines": _tail(path, 30)}
    except Exception:  # noqa: BLE001
        return {"name": "", "lines": []}


# Mirrors scripts/titan_engine.py CONFIGS (keep in sync): the runner executes
# these in order, 3 passes x 6 cells each = 72 cells. Used only to render the
# "still waiting" queue view; if they drift, the queue is still derived from
# which run_keys are actually present in the JSONL.
LIVE_PLAN = [
    ("Q8UB1024", []),
    ("Q8UB1024-dub256", ["--spec-draft-n-ubatch", "256"]),
    ("Q8UB1024-poll100", ["--poll", "100", "--poll-batch", "1"]),
    ("Q8UB1024-psplit25", ["--spec-draft-p-split", "0.25"]),
]
LIVE_CELLS = ["retrieval1", "retrieval2", "json1", "json2", "prose1", "prose2"]


def _queue_spec(suite_name: str) -> list[tuple] | None:
    """Expected (config, pass, cell) plan for suites with a queue view.

    Mirrors the runner scripts (keep in sync):
    · titan_engine: LIVE_PLAN x passes 1-3 x LIVE_CELLS
    · ncmoe_ladder: Q8-NC25/23/21/19/17 x passes 1-3 x LIVE_CELLS
      (probe pass 99 = retrieval2+json1 for NC19/NC17 only)
    """
    if suite_name == "titan_engine/titan_engine.jsonl":
        return [(cfg, p, cell) for cfg, _e in LIVE_PLAN for p in (1, 2, 3) for cell in LIVE_CELLS]
    if suite_name == "ncmoe_ladder/ncmoe_ladder.jsonl":
        # Probe (pass99) proved NC19/NC17 fall off the VRAM-spill cliff
        # (pp 211/88, tg 55/31) -- full runs only for NC25/23/21.
        spec = []
        for nc in (19, 17):  # probe pass actually run (retrieval2 + json1)
            spec += [(f"Q8-NC{nc}", 99, c) for c in ("retrieval2", "json1")]
        for nc in (25, 23):  # NC21 full = locked Q8BASE already done; skipped per operator
            spec += [(f"Q8-NC{nc}", p, cell) for p in (1, 2, 3) for cell in LIVE_CELLS]
        return spec
    if suite_name.endswith("bench_iq3.jsonl"):
        return [(k, p, c) for k in ("IQ3-NC21-512", "IQ3-NC17-512", "IQ3-NC13-512",
                                   "IQ3-NC13-1024", "IQ3-NC17-1024", "IQ3-NC9-1024",
                                   "IQ3-NC5-1024", "IQ3-NC9-512", "IQ3-NC3-1024",
                                   "IQ3-NC0-1024")
                for p in (1, 2) for c in ("retrieval1", "retrieval2", "json1", "prose1")]
    if suite_name.endswith("bench_iq2.jsonl"):
        return [(k, p, c) for k in ("IQ2-NC21-512", "IQ2-NC17-512", "IQ2-NC13-512",
                                   "IQ2-NC13-1024", "IQ2-NC17-1024", "IQ2-NC9-1024",
                                   "IQ2-NC5-1024", "IQ2-NC9-512", "IQ2-NC3-1024",
                                   "IQ2-NC0-1024")
                for p in (1, 2) for c in ("retrieval1", "retrieval2", "json1", "prose1")]
    if suite_name.endswith("bench_phase0ad.jsonl"):
        return [(f"AD2-{tag}-NC13-1024-d{d}", p, c)
                for tag in ("base", "nommvq") for d in (3, 1)
                for p in (1, 2) for c in ("retrieval1", "retrieval2", "json1", "prose1")]
    if suite_name.endswith("bench_ista32k.jsonl"):
        return [(k, p, c) for k in ("ISTA32-NC0-1024", "ISTA32-NC3-1024", "ISTA32-NC5-1024",
                                   "ISTA32-NC9-1024", "ISTA32-NC13-1024", "ISTA32-NC17-1024",
                                   "ISTA32-NC9-512", "ISTA32-NC13-512")
                for p in (1, 2) for c in ("retrieval1", "retrieval2", "json1", "prose1")]
    if suite_name.endswith("bench_ista_needle256k.jsonl"):
        return [("ISTA-NC9-1024-NEEDLE256K", 1, "retrieval1"),
                ("ISTA-NC9-1024-NEEDLE256K", 2, "retrieval2")]
    if suite_name.endswith("bench_ista_needle102k.jsonl"):
        return [("ISTA-NC9-1024-NEEDLE", 1, "retrieval1"),
                ("ISTA-NC9-1024-NEEDLE", 2, "retrieval2")]
    if suite_name.endswith("bench_ista.jsonl"):
        return [(k, p, c) for k in ("ISTA-NC5-1024", "ISTA-NC9-1024", "ISTA-NC13-1024",
                                   "ISTA-NC17-1024")
                for p in (1, 2) for c in ("retrieval1", "retrieval2", "json1", "prose1")]
    if suite_name.endswith("suite256.jsonl"):
        return [(k, p, c) for k in ("P1-nc24-ub1024-off", "P2-nc24-ub1024-d3",
                                   "P3-nc22-ub1024-d3", "P4-nc26-ub2048-off")
                for p in (1, 2) for c in ("retrieval1", "retrieval2", "json1", "prose1")]
    if suite_name == "proc_tuning/proc_tuning.jsonl":
        # Stage A closed no-promote (probe CTL ~= variants); full cells cancelled
        # per operator -- queue mirrors probe rows only.
        return [(k, 99, c) for k in ("PIN", "PINPRIO", "PINPRIOWS")
                for c in ("retrieval2", "json1")]
    return None


def _live_queue(suite_rows: list[dict], hb_detail: str, spec: list[tuple]) -> dict:
    """Derive still-waiting cells for the live suite plan from done run_keys.

    States: done (in JSONL) · running (the cell named in the heartbeat detail)
    · waiting (everything else, in plan order).
    """
    keys = {r.get("run_key") for r in suite_rows if r.get("run_key")}
    # current cell: heartbeat detail looks like
    # "Q8UB1024-dub256 pass3 retrieval2 ctx=..." (handover text may vary)
    cur_cfg, cur_pass, cur_cell = "", 0, ""
    m = re.search(r"(\S+)\s+pass(\d+)\s+(\S+)", hb_detail or "")
    if m:
        cur_cfg, cur_pass, cur_cell = m.group(1), int(m.group(2)), m.group(3)
    plan, done_n, wait_n = [], 0, 0
    for cfg_key, p, cell in spec:
        # run_key shape in the runner scripts:
        # "{key} pass{p} {cell} ctx=... (tag differs per extra args)"
        state = "waiting"
        for k in keys:
            if k.startswith(f"{cfg_key} pass{p} {cell} "):
                state = "done"
                break
        if cfg_key == cur_cfg and p == cur_pass and cell == cur_cell and state != "done":
            state = "running"
        if state == "done":
            done_n += 1
        elif state == "waiting":
            wait_n += 1
        plan.append({"config": cfg_key, "pass": p, "cell": cell, "state": state})
    # first waiting/running in plan order = "next up"
    nxt = next((x for x in plan if x["state"] in ("running", "waiting")), None)
    return {
        "total": len(plan),
        "done": done_n,
        "waiting": wait_n,
        "current": {"config": cur_cfg, "pass": cur_pass, "cell": cur_cell} if cur_cfg else None,
        "next": nxt,
        "queue": plan,
    }


def status() -> dict:
    rows = _rows()
    latest = []
    for r in rows[-14:]:
        latest.append({
            "ctx": r.get("ctx"), "kv": r.get("kv"), "mtp": r.get("mtp"),
            "workload": r.get("workload"), "residency": r.get("residency"),
            "pp": r.get("prefill_tps"), "tg": r.get("decode_tps"),
            "needle": "%s/3" % (r.get("needle_found") if r.get("needle_found") is not None else "?"),
            "stability": r.get("stability"),
        })
    suite_rows, suite_name = _suite_rows()
    # Live = newest sidecar suite (incl. the in-flight titan_engine/32K runs) when
    # it has rows; otherwise fall back to the main matrix tail.
    live_latest = suite_rows[-16:] if suite_rows else latest
    passed = sum(1 for r in suite_rows if r.get("ok"))
    failed = sum(1 for r in suite_rows if not r.get("ok"))
    done_cells = len({r.get("run_key") for r in suite_rows if r.get("run_key")})
    hb_now = _heartbeat() or {}
    _spec = _queue_spec(suite_name)
    queue = _live_queue(suite_rows, hb_now.get("detail") or "", _spec) if _spec else {
        "total": 0, "done": done_cells, "waiting": 0, "current": None, "next": None, "queue": []}
    ip = lan_ip()
    pc_state = {}
    try:
        pc_state = pc.sampler().sample()
    except Exception:  # noqa: BLE001
        pc_state = {}
    return {
        "now": _now(),
        "server_uptime_s": round(_now() - START, 1),
        "url": f"http://{ip}:{PORT}/" if ip else None,
        "download": download_state(),
        "runner": runner_state(),
        "rows": len(rows),
        "latest": latest,
        "live_latest": live_latest,
        "live_suite": suite_name,
        "live_passed": passed,
        "live_failed": failed,
        "live_done": done_cells,
        "queue": queue,
        "best": _best(rows),
        "report_ready": os.path.isfile(os.path.join(OUT, "BENCHMARK_REPORT.md")),
        "log": _tail(os.path.join(OUT, "bench.log")),
        "live_log": _live_log(),
        "pc": pc_state,
    }


# ---------------------------------------------------------------------------
# siren wav (generated once, served to the phone)
# ---------------------------------------------------------------------------

def alarm_wav() -> bytes:
    with _LOCK:
        if _CACHE["alarm"] is not None:
            return _CACHE["alarm"]
    rate = 22050
    seconds = 6.0
    n = int(rate * seconds)
    buf = io.BytesIO()
    data = bytearray()
    for i in range(n):
        t = i / rate
        # two-tone siren: 950 Hz and 660 Hz, alternating every 0.45 s
        f = 950.0 if (int(t / 0.45) % 2 == 0) else 660.0
        env = min(1.0, (t % 0.45) / 0.02, (0.45 - (t % 0.45)) / 0.03)
        env = max(0.0, min(1.0, env))
        v = int(28000 * env * math.sin(2 * math.pi * f * t))
        data += struct.pack("<h", max(-32768, min(32767, v)))
    buf.write(b"RIFF")
    buf.write(struct.pack("<I", 36 + len(data)))
    buf.write(b"WAVEfmt ")
    buf.write(struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16))
    buf.write(b"data")
    buf.write(struct.pack("<I", len(data)))
    buf.write(data)
    out = buf.getvalue()
    with _LOCK:
        _CACHE["alarm"] = out
    return out


# ---------------------------------------------------------------------------
# page
# ---------------------------------------------------------------------------
PAGE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "monitor_page.html")


def page() -> bytes:
    try:
        with open(PAGE_PATH, "rb") as f:
            return f.read()
    except OSError:
        return (b"<!doctype html><meta name=viewport content='width=device-width'>"
                b"<body style='background:#07080b;color:#e8edf5;font-family:system-ui;padding:24px'>"
                b"<h2>monitor_page.html is missing</h2>"
                b"<p>Expected next to bench_monitor.py in scripts/.</p>")


# ---------------------------------------------------------------------------
# access control
#
# Read-only benchmark data stays open on the LAN (the alarm tab may already be
# armed on the phone).  Chat, screen and every control action need the code in
# data/bench/monitor.key, sent as ?k=... or X-Titan-Key.
# ---------------------------------------------------------------------------
_KEY_LOCK = threading.Lock()
_KEY = ""


def access_key() -> str:
    global _KEY
    with _KEY_LOCK:
        if _KEY:
            return _KEY
        path = os.path.join(OUT, "monitor.key")
        try:
            k = open(path, encoding="utf-8").read().strip()
        except OSError:
            k = ""
        if not k:
            k = secrets.token_hex(4).upper()
            try:
                os.makedirs(OUT, exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(k + "\n")
            except OSError:
                pass
        _KEY = k
        return _KEY


def _client_ok(addr: str) -> bool:
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_private


BENCH_FILES = ("benchmark_results.csv", "benchmark_results.json", "BENCHMARK_REPORT.md",
               "bench.log", "benchmark_runs.jsonl", "console.log", "watchdog.log",
               "AUTO_DONE.txt", "AUTO_FAILED.txt")

CRITICAL_PROCS = {"system", "registry", "memory compression", "smss.exe", "csrss.exe",
                  "wininit.exe", "services.exe", "lsass.exe", "winlogon.exe", "explorer.exe"}

_SHOT_LOCK = threading.Lock()
_SHOT_CACHE: dict = {"ts": 0.0, "png": b""}


def screen_png(width: int) -> bytes:
    with _SHOT_LOCK:
        if _SHOT_CACHE["png"] and _now() - _SHOT_CACHE["ts"] < 0.6:
            return _SHOT_CACHE["png"]
        width = max(320, min(1600, width))
        png = pc.screenshot_png(max_w=width)
        _SHOT_CACHE["png"] = png
        _SHOT_CACHE["ts"] = _now()
        return png


# ---------------------------------------------------------------------------
# http
# ---------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "TitanRemote/2.0"

    # -- plumbing ----------------------------------------------------------
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, default=str).encode("utf-8"), "application/json")

    def _query(self) -> dict:
        q = urllib.parse.urlparse(self.path).query
        return urllib.parse.parse_qs(q)

    def _authorized(self) -> bool:
        if not _client_ok(self.client_address[0]):
            return False
        supplied = (self.headers.get("X-Titan-Key") or "").strip()
        if not supplied:
            supplied = (self._query().get("k") or [""])[0].strip()
        try:
            return secrets.compare_digest(supplied.upper(), access_key().upper())
        except Exception:  # noqa: BLE001
            return False

    def _deny(self) -> None:
        self._json({"ok": False, "error": "unauthorized"}, 401)

    def log_message(self, fmt: str, *args) -> None:  # silent
        pass

    def handle_error(self, request, client_address) -> None:
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionAbortedError, ConnectionResetError,
                            BrokenPipeError, TimeoutError, OSError)):
            return
        super().handle_error(request, client_address)

    # -- GET ---------------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        path = urllib.parse.urlparse(self.path).path
        try:
            if path in ("/", "/index.html"):
                self._send(200, page(), "text/html; charset=utf-8")
            elif path == "/api/status":
                try:
                    self._json(status())
                except Exception:  # noqa: BLE001
                    self._json({"ok": False, "error": traceback.format_exc()[-800:]})
            elif path == "/api/rows":
                self._json(_rows())
            elif path == "/api/events":
                self._events()
            elif path == "/api/report":
                raw = _read_text(os.path.join(OUT, "BENCHMARK_REPORT.md"), 400_000) or "report not written yet\n"
                self._send(200, raw.encode("utf-8"), "text/plain; charset=utf-8")
            elif path == "/api/download":
                self._download()
            elif path == "/alarm.wav":
                self._send(200, alarm_wav(), "audio/wav")
            elif path == "/favicon.ico":
                self._send(204, b"", "image/x-icon")
            elif path == "/screen.png":
                if not self._authorized():
                    return self._deny()
                try:
                    w = int((self._query().get("w") or ["900"])[0])
                except ValueError:
                    w = 900
                try:
                    self._send(200, screen_png(w), "image/png")
                except Exception:  # noqa: BLE001
                    self._json({"ok": False, "error": "screen capture failed"}, 500)
            elif path == "/api/pc":
                if not self._authorized():
                    return self._deny()
                self._json(pc.sampler().sample())
            elif path == "/api/pc/procs":
                if not self._authorized():
                    return self._deny()
                self._json({"procs": pc.sampler().procs(16)})
            elif path == "/api/pc/windows":
                if not self._authorized():
                    return self._deny()
                self._json({"windows": pc.windows()})
            elif path == "/api/chat/sessions":
                if not self._authorized():
                    return self._deny()
                self._json({"sessions": chat.sessions(), "cli": bool(chat.CLI)})
            elif path == "/api/chat/state":
                if not self._authorized():
                    return self._deny()
                sid = (self._query().get("sid") or [""])[0]
                if not sid.startswith("ses"):
                    return self._json({"ok": False, "error": "bad sid"}, 400)
                try:
                    limit = max(4, min(40, int((self._query().get("limit") or ["16"])[0])))
                except ValueError:
                    limit = 16
                force = (self._query().get("force") or ["0"])[0] == "1"
                try:
                    self._json(chat.state(sid, limit, force))
                except chat.ChatError as e:
                    self._json({"sid": sid, "items": [], "pending": [], "busy": False,
                                "error": str(e)}, 200)
            else:
                self._send(404, b"not found\n", "text/plain")
        except Exception:  # noqa: BLE001
            self._json({"ok": False, "error": traceback.format_exc()[-700:]}, 500)

    def _download(self) -> None:
        name = (self._query().get("name") or [""])[0]
        name = os.path.basename(name)
        if name not in BENCH_FILES:
            return self._send(404, b"unknown file\n", "text/plain")
        path = os.path.join(OUT, name)
        try:
            with open(path, "rb") as f:
                data = f.read(60_000_000)
        except OSError:
            return self._send(404, b"not written yet\n", "text/plain")
        ctype = "text/csv" if name.endswith(".csv") else (
            "application/json" if name.endswith(".json") else "text/plain; charset=utf-8")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    # -- POST --------------------------------------------------------------
    def do_POST(self) -> None:  # noqa: N802
        path = urllib.parse.urlparse(self.path).path
        if not self._authorized():
            return self._deny()
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n > 200_000:
            return self._json({"ok": False, "error": "body too large"}, 413)
        raw = self.rfile.read(n) if n else b"{}"
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
            if not isinstance(body, dict):
                body = {}
        except (ValueError, UnicodeDecodeError):
            return self._json({"ok": False, "error": "bad json"}, 400)
        try:
            if path == "/api/chat/send":
                sid = str(body.get("sid") or "")
                if not sid.startswith("ses"):
                    return self._json({"ok": False, "error": "bad sid"}, 400)
                res = chat.send(sid, str(body.get("text") or ""), str(body.get("delivery") or "queue"))
                return self._json({"ok": True, "result": res})
            if path == "/api/chat/interrupt":
                sid = str(body.get("sid") or "")
                if not sid.startswith("ses"):
                    return self._json({"ok": False, "error": "bad sid"}, 400)
                return self._json({"ok": True, "result": chat.interrupt(sid)})
            if path == "/api/chat/permission":
                sid = str(body.get("sid") or "")
                pid_ = str(body.get("id") or "")
                if not sid.startswith("ses") or not pid_.startswith("per"):
                    return self._json({"ok": False, "error": "bad ids"}, 400)
                return self._json({"ok": True, "result": chat.permission_reply(sid, pid_, str(body.get("decision") or ""))})
            if path == "/api/pc/click":
                return self._json({"ok": True, "result": pc.click(float(body.get("x") or 0),
                                                                  float(body.get("y") or 0),
                                                                  str(body.get("button") or "left"),
                                                                  bool(body.get("double")))})
            if path == "/api/pc/key":
                return self._json(pc.key(str(body.get("combo") or "")))
            if path == "/api/pc/type":
                return self._json(pc.type_text(str(body.get("text") or "")))
            if path == "/api/pc/lock":
                return self._json(pc.lock())
            if path == "/api/pc/focus":
                return self._json({"ok": pc.focus(int(body.get("hwnd") or 0))})
            if path == "/api/pc/kill":
                return self._json(kill_pid(int(body.get("pid") or 0)))
            return self._send(404, b"not found\n", "text/plain")
        except chat.ChatError as e:
            self._json({"ok": False, "error": str(e)[:500]})
        except (TypeError, ValueError) as e:
            self._json({"ok": False, "error": f"bad request: {e}"}, 400)
        except Exception:  # noqa: BLE001
            self._json({"ok": False, "error": traceback.format_exc()[-500:]}, 500)

    # -- sse ---------------------------------------------------------------
    def _events(self) -> None:
        """Server-sent events: pushes status even when the phone throttles timers."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        try:
            while True:
                try:
                    payload = json.dumps(status(), default=str)
                except Exception:  # noqa: BLE001
                    payload = json.dumps({"ok": False, "error": traceback.format_exc()[-400:]})
                self.wfile.write(b"data: " + payload.encode() + b"\n\n")
                self.wfile.flush()
                time.sleep(2.0)
        except (BrokenPipeError, ConnectionResetError, ValueError, OSError):
            return


def kill_pid(pid: int) -> dict:
    if pid <= 4:
        return {"ok": False, "error": "refused"}
    if pid in (os.getpid(),):
        return {"ok": False, "error": "refused (self)"}
    names = {p["pid"]: p["name"] for p in pc.procs_raw()}
    name = (names.get(pid) or "").lower()
    if name in CRITICAL_PROCS:
        return {"ok": False, "error": f"refused ({name})"}
    if not name:
        return {"ok": False, "error": "pid not found"}
    return pc.kill(pid)


def main() -> int:
    global OUT, PORT
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--bind", default="0.0.0.0")
    a = ap.parse_args()
    OUT, PORT = os.path.abspath(a.out), a.port
    os.makedirs(OUT, exist_ok=True)
    key = access_key()
    httpd = ThreadingHTTPServer((a.bind, PORT), Handler)
    httpd.daemon_threads = True
    ip = lan_ip()
    print(f"TITAN remote on http://{ip or '127.0.0.1'}:{PORT}/?k={key}", flush=True)
    print(f"local: http://127.0.0.1:{PORT}/?k={key}", flush=True)
    print(f"access code: {key}  (data/bench/monitor.key)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
