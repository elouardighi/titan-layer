import io, os, sys

p = r"C:\Users\SAKISAKI\TITAN AI MODUL\titan_layer\server.py"
src = io.open(p, encoding="utf-8").read()

START = "# Model downloads with progress tracking"
END = "# OpenAI compatible surface"
SEP = "# ---------------------------------------------------------------------------\n"

i = src.index(START)
i = src.rindex(SEP, 0, i)
j = src.index(END)
j = src.rindex(SEP, 0, j)

NEW = '''# ---------------------------------------------------------------------------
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
    if state and state["proc"].returncode is None:
        raise HTTPException(400, f"already downloading: {key}")

    script = os.path.join(ROOT, meta["script"])
    if not os.path.isfile(script):
        raise HTTPException(404, f"download script missing: {meta['script']}")

    env = os.environ.copy()
    env["TITAN_AUTO"] = "1"  # let scripts run without interactive prompts
    try:
        proc = await asyncio.create_subprocess_shell(
            f'powershell -NoProfile -ExecutionPolicy Bypass -File "{script}"',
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
    if state:
        rc = state["proc"].returncode
        now = time.time()
        dt = now - state["last_ts"]
        if dt >= 0.5:
            delta = have - state["last_bytes"]
            inst = max(0.0, delta / dt) if dt > 0 else 0.0
            # exponential smoothing
            state["speed_bps"] = (state["speed_bps"] * 0.6 + inst * 0.4) if state["speed_bps"] else inst
            state["last_ts"] = now
            state["last_bytes"] = have
        speed = state["speed_bps"]
        if rc is None:
            status = "downloading"
        elif rc == 0:
            status = "complete"
        else:
            status = "failed"
            error = state.get("error") or f"exit code {rc}"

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


'''

src = src[:i] + NEW + src[j:]
io.open(p, "w", encoding="utf-8").write(src)
print("spliced OK; new length", len(src))
