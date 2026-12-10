"""Start the engine, wait for readiness, run one measured completion, optionally hold."""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from titan_layer import bench, engine as engine_mod  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--ncmoe", type=int, default=20)
    ap.add_argument("--ngl", type=int, default=99)
    ap.add_argument("--ck", default="q8_0")
    ap.add_argument("--cv", default="q8_0")
    ap.add_argument("--batch", type=int, default=2048)
    ap.add_argument("--ubatch", type=int, default=512)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--no-fa", action="store_true")
    ap.add_argument("--lv", type=int, default=3)
    ap.add_argument("--load-mode", default="auto")
    ap.add_argument("--moe-cache", type=int, default=0)
    ap.add_argument("--moe-cache-share", type=float, default=0.0)
    ap.add_argument("--n-predict", type=int, default=48)
    ap.add_argument("--hold", type=float, default=0)
    args = ap.parse_args()

    cfg = engine_mod.ServerConfig(ctx_size=args.ctx, n_cpu_moe=args.ncmoe,
                                  n_gpu_layers=args.ngl, cache_type_k=args.ck,
                                  cache_type_v=args.cv, batch_size=args.batch,
                                  ubatch_size=args.ubatch, threads=args.threads,
                                  threads_batch=args.threads, flash_attn=not args.no_fa,
                                  log_verbosity=args.lv, load_mode=args.load_mode,
                                  moe_cache_mib=args.moe_cache,
                                  moe_cache_cpu_share=args.moe_cache_share)
    eng = engine_mod.Engine(log=lambda *a, **k: None)
    t0 = time.time()
    eng.start(cfg)
    try:
        eng.wait_ready(timeout=1800, on_tick=lambda t: print(f"  loading {t:5.0f}s", end="\r", flush=True))
    except Exception as e:  # noqa: BLE001
        print("\nLOAD FAILED:", e)
        print("\n".join(eng.recent_log[-40:]))
        eng.stop()
        return 2
    print(f"\nready in {time.time()-t0:.1f}s")
    print(json.dumps(eng.load_report, indent=1))
    base = f"http://{cfg.host}:{cfg.port}"
    r = bench.complete(base, "Explain in two sentences why a mixture-of-experts model has a lower compute cost per token than a dense model.", n_predict=args.n_predict)
    print("\ncompletion:", r.get("content", "")[:400])
    print("timings:", json.dumps(r.get("timings", {}), indent=1))
    if args.hold:
        print(f"holding for {args.hold}s")
        time.sleep(args.hold)
    eng.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
