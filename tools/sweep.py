"""Manual configuration sweep: loads each candidate for real and measures it."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from titan_layer import engine as engine_mod, hardware  # noqa: E402
from titan_layer.lab import Lab, LabDB  # noqa: E402


DEFAULT = [
    ("ncmoe=8", {"n_cpu_moe": 8}),
    ("ncmoe=12", {"n_cpu_moe": 12}),
    ("ncmoe=16", {"n_cpu_moe": 16}),
    ("ncmoe=20", {"n_cpu_moe": 20}),
    ("ncmoe=24", {"n_cpu_moe": 24}),
    ("ncmoe=28", {"n_cpu_moe": 28}),
    ("ncmoe=32", {"n_cpu_moe": 32}),
    ("ncmoe=40", {"n_cpu_moe": 40}),
    ("cache=4096", {"n_cpu_moe": 40, "moe_cache_mib": 4096}),
    ("cache=6144", {"n_cpu_moe": 40, "moe_cache_mib": 6144}),
    ("cache=8192", {"n_cpu_moe": 40, "moe_cache_mib": 8192}),
    ("cache=10240", {"n_cpu_moe": 40, "moe_cache_mib": 10240}),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--n-predict", type=int, default=48)
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--configs", default=None, help="JSON list of [label, {fields}]")
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    confs = json.load(open(args.configs)) if args.configs else DEFAULT
    if args.only:
        confs = [c for c in confs if c[0] in args.only]

    eng = engine_mod.Engine()
    tele = hardware.Telemetry()
    tele.start()
    lab = Lab(eng, None, tele)
    db = LabDB()
    eid = db.new_experiment("sweep", "sweep", json.dumps({"ctx": args.ctx}))
    results = []
    reference = None
    print(f"{len(confs)} candidates, ctx={args.ctx}, n_predict={args.n_predict}")
    for label, delta in confs:
        cfg = engine_mod.ServerConfig(ctx_size=args.ctx)
        for k, v in delta.items():
            setattr(cfg, k, v)
        print(f"\n=== {label} ===", flush=True)
        r = lab.quick_score(cfg, label, ctx=args.ctx, n_predict=args.n_predict,
                            repeats=args.repeats, eid=eid, reference=reference)
        if r.get("ok") and reference is None:
            reference = r.get("quality")
        results.append(r)
        if r.get("ok"):
            print(f"  decode {r['decode_tps']:.2f} tok/s | prefill {r['prefill_tps']:.0f} tok/s "
                  f"| vram {r['peak_vram']/1e9:.2f} GB | ram {r['peak_ram']/1e9:.2f} GB "
                  f"| load {r['load'].get('load_seconds')}s")
        else:
            print(f"  REJECTED: {r.get('error') or r.get('reasons')}")
        with open(args.out or os.path.join(engine_mod.DATA_DIR, "sweep.json"), "w") as f:
            json.dump(results, f, indent=1, default=str)

    ok = [r for r in results if r.get("ok") and r.get("decode_tps")]
    if ok:
        best = max(ok, key=lambda r: r["decode_tps"])
        print(f"\nBEST: {best['label']} — {best['decode_tps']:.2f} tok/s "
              f"(vram {best['peak_vram']/1e9:.2f} GB)")
        db.finish_experiment(eid, "completed", json.dumps({"best": best["label"]}))
    else:
        db.finish_experiment(eid, "failed", "no accepted config")
    tele.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
