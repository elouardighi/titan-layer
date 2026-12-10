"""Inspect a LemonSlice model directory and emit architecture + integrity reports."""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from titan_layer import lemonslice  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--out", default=None, help="write the full architecture report here")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    inv = lemonslice.load_inventory(args.root, deep_validate=True)
    rep = lemonslice.arch_report(inv)
    summ = inv.summary()
    if not args.quiet:
        print(json.dumps(summ, indent=2)[:6000])
        print("\nper-layer:")
        for l in rep["layers"]:
            print(f"  layer {l['layer']:2d} {l['kind']:9s} {l['size_bytes']/1e6:7.1f} MB  "
                  f"experts={l['expert_count']} expert_bytes={l['expert_tensor_bytes']/1e6:7.1f} MB  "
                  f"types={','.join(l['quant_types'])}")
    if args.out:
        os.makedirs(os.path.dirname(args.out), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(rep, f, indent=1)
        print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
