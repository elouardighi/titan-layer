#!/usr/bin/env python
"""
TITAN LAYER - local inference application for Qwen3.5-35B-A3B (LemonSlice GGUF)
on an AMD RX 7800 XT + Ryzen 7 8700F + 16 GB DDR5 machine.

Commands:
  python titan.py serve            start the API + dashboard on :1234
  python titan.py load             start llama-server with the saved config
  python titan.py bench-context    run the 4K..100K context ladder
  python titan.py inspect          validate the model repository
  python titan.py repack           reconstruct the monolithic GGUF
  python titan.py doctor           print detected hardware
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from titan_layer import bench, engine as engine_mod, hardware, lemonslice  # noqa: E402
from titan_layer.lab import Lab, LabDB  # noqa: E402
from titan_layer.brain import Brain  # noqa: E402


def cmd_doctor(_args) -> int:
    print(json.dumps({
        "cpu": hardware.cpu_info(),
        "ram": hardware.available_ram(),
        "disk": hardware.disk_info("C"),
        "nvme": hardware.nvme_info(),
        "vulkan": hardware.vulkan_devices(engine_mod.VENDOR_DIR),
        "llama_cpp": engine_mod.VENDOR_DIR,
        "llama_exe": os.path.exists(os.path.join(engine_mod.VENDOR_DIR, "llama-server.exe")),
        "model": engine_mod.model_path(),
        "model_present": os.path.exists(engine_mod.model_path()),
    }, indent=2))
    return 0


def cmd_serve(args) -> int:
    import uvicorn
    if args.open:
        import threading
        import webbrowser
        threading.Timer(2.0, lambda: webbrowser.open("http://127.0.0.1:1234")).start()
    uvicorn.run("titan_layer.server:app", host=args.host, port=args.port, log_level="info",
                reload=False, workers=1)
    return 0


def cmd_load(args) -> int:
    eng = engine_mod.Engine()
    cfg = engine_mod.ServerConfig(ctx_size=args.ctx, n_cpu_moe=args.ncmoe,
                                  n_gpu_layers=args.ngl)
    if args.config and os.path.exists(args.config):
        with open(args.config, "r", encoding="utf-8") as f:
            doc = json.load(f)
        for k, v in (doc.get("server") or {}).items():
            if hasattr(cfg, k):
                setattr(cfg, k, v)
    eng.start(cfg)
    print(f"waiting for model load (log: {eng.log_path})")
    eng.wait_ready(timeout=1800, on_tick=lambda t: print(f"  {t:5.0f}s …", end="\r"))
    print("\nready:", json.dumps(eng.load_report, indent=2))
    print("server at", f"http://{cfg.host}:{cfg.port}")
    try:
        while True:
            time.sleep(2)
    except KeyboardInterrupt:
        eng.stop()
    return 0


def cmd_inspect(args) -> int:
    inv = lemonslice.load_inventory(args.root)
    rep = lemonslice.arch_report(inv)
    os.makedirs(engine_mod.REPACK_DIR, exist_ok=True)
    out = os.path.join(engine_mod.REPACK_DIR, f"{engine_mod.MODEL_NAME}.arch.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=1)
    print(json.dumps(inv.summary(), indent=2))
    print("report ->", out)
    return 0


def cmd_repack(args) -> int:
    return subprocess.call([sys.executable, os.path.join(ROOT, "tools", "repack_model.py"),
                            args.root] + (["--out", args.out] if args.out else []))


def cmd_bench_context(args) -> int:
    eng = engine_mod.Engine()
    tele = hardware.Telemetry()
    tele.start()
    cfg = engine_mod.ServerConfig(ctx_size=args.max_ctx, n_cpu_moe=args.ncmoe,
                                  cache_type_k=args.ck, cache_type_v=args.cv,
                                  batch_size=args.batch, ubatch_size=args.ubatch)
    if args.config and os.path.exists(args.config):
        with open(args.config, "r", encoding="utf-8") as f:
            doc = json.load(f)
        for k, v in (doc.get("server") or {}).items():
            if hasattr(cfg, k):
                setattr(cfg, k, v)
    cfg.ctx_size = args.max_ctx
    print(f"loading model with ctx={cfg.ctx_size} ncmoe={cfg.n_cpu_moe} "
          f"kv={cfg.cache_type_k}/{cfg.cache_type_v}")
    eng.start(cfg)
    eng.wait_ready(timeout=1800, on_tick=lambda t: print(f"  load {t:5.0f}s", end="\r"))
    print("\nload report:", json.dumps(eng.load_report))
    base = f"http://{cfg.host}:{cfg.port}"
    lab = Lab(eng, Brain(), tele)
    db = LabDB()
    eid = db.new_experiment("context-ladder", "context", json.dumps(cfg.to_dict()))
    results = []
    for ctx in args.levels:
        if ctx > args.max_ctx:
            continue
        print(f"\n=== context {ctx} ===")
        m = lab.needle_test(base, ctx, n_predict=args.n_predict)
        db.add_run(eid, m, cfg.to_dict())
        results.append(m.to_dict())
        print(json.dumps({k: m.to_dict()[k] for k in (
            "ctx_target", "prompt_tokens", "generated_tokens", "prefill_tps", "decode_tps",
            "ttft_ms", "peak_vram", "peak_ram_used", "needle_ok", "ok", "error")}, indent=1))
        print("answer:", (m.output or "").strip()[:160].replace("\n", " "))
        if not m.ok:
            print("stopping ladder: request failed")
            break
    db.finish_experiment(eid, "completed", json.dumps([r.get("needle_ok") for r in results]))
    with open(os.path.join(engine_mod.DATA_DIR, "context-results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=1)
    eng.stop()
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(prog="titan")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("serve"); s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=1234); s.add_argument("--open", action="store_true")
    s.set_defaults(fn=cmd_serve)

    s = sub.add_parser("load"); s.add_argument("--ctx", type=int, default=32768)
    s.add_argument("--ncmoe", type=int, default=0); s.add_argument("--ngl", type=int, default=99)
    s.add_argument("--config", default=None); s.set_defaults(fn=cmd_load)

    s = sub.add_parser("inspect"); s.add_argument("--root", default=os.path.join(ROOT, "models", "lemonslice"))
    s.set_defaults(fn=cmd_inspect)

    s = sub.add_parser("repack"); s.add_argument("--root", default=os.path.join(ROOT, "models", "lemonslice"))
    s.add_argument("--out", default=None); s.set_defaults(fn=cmd_repack)

    s = sub.add_parser("doctor"); s.set_defaults(fn=cmd_doctor)

    s = sub.add_parser("bench-context")
    s.add_argument("--max-ctx", type=int, default=100000)
    s.add_argument("--levels", type=int, nargs="*",
                   default=[4096, 8192, 16384, 32768, 49152, 65536, 81920, 100000])
    s.add_argument("--ncmoe", type=int, default=24)
    s.add_argument("--ck", default="q8_0"); s.add_argument("--cv", default="q8_0")
    s.add_argument("--batch", type=int, default=2048); s.add_argument("--ubatch", type=int, default=512)
    s.add_argument("--n-predict", type=int, default=24)
    s.add_argument("--config", default=None)
    s.set_defaults(fn=cmd_bench_context)

    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
