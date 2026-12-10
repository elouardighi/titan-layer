"""Start the engine once and run several requests to separate warm-up from steady state."""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from titan_layer import bench, engine as engine_mod


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--ncmoe", type=int, default=20)
    ap.add_argument("--ubatch", type=int, default=512)
    ap.add_argument("--batch", type=int, default=2048)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--no-fa", action="store_true")
    ap.add_argument("--moe-cache", type=int, default=0)
    ap.add_argument("--load-mode", default="auto")
    ap.add_argument("--prompt-tokens", type=int, default=0)
    ap.add_argument("--n-predict", type=int, default=32)
    args = ap.parse_args()

    cfg = engine_mod.ServerConfig(ctx_size=args.ctx, n_cpu_moe=args.ncmoe,
                                  ubatch_size=args.ubatch, batch_size=args.batch,
                                  threads=args.threads, threads_batch=args.threads,
                                  flash_attn=not args.no_fa, moe_cache_mib=args.moe_cache,
                                  load_mode=args.load_mode)
    eng = engine_mod.Engine()
    eng.start(cfg)
    eng.wait_ready(timeout=1800)
    base = f"http://{cfg.host}:{cfg.port}"
    print("loaded:", json.dumps(eng.load_report))

    short = "Explain what a KV cache is in one sentence."
    if args.prompt_tokens:
        long_prompt, secret, n = bench.build_long_prompt(base, args.prompt_tokens)
        print(f"long prompt tokens: {n}")
    else:
        long_prompt, secret, n = None, None, 0

    for i in range(3):
        r = bench.complete(base, short, n_predict=args.n_predict)
        t = r.get("timings", {})
        print(f"short run {i}: prompt {t.get('prompt_n')} tok {t.get('prompt_per_second'):.1f} t/s | "
              f"decode {t.get('predicted_per_second'):.2f} t/s")
    if long_prompt:
        for i in range(2):
            r = bench.complete(base, long_prompt + "\n\nSummarize the log in one line.", n_predict=args.n_predict)
            t = r.get("timings", {})
            print(f"long run {i}: prompt {t.get('prompt_n')} tok {t.get('prompt_per_second'):.1f} t/s | "
                  f"decode {t.get('predicted_per_second'):.2f} t/s | ttft {t.get('prompt_ms')/1000:.1f}s")
    eng.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
