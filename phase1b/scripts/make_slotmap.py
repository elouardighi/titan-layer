"""Slotmap builder: merge route frequency CSVs (nc21 layers 0-20, nc25 layers 21-24),
assign top-K experts per layer under a byte budget, emit slotmap.bin + summary.

slotmap.bin format (simple, parsed by C++ patch):
  header: u32 magic 'TSL1', u32 n_layers, u32 budget_bytes_lo? -> see builder output
  per layer record: i32 layer, i32 n_slots, then n_slots x i32 expert_ids (slot order)
Expert byte cost per layer from brain tensor spans (gate+up+down per expert).
Usage: python make_slotmap.py <budget_gib> <ncpu_layers> <out.bin>
"""
from __future__ import annotations

import csv
import collections
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)


def load_freq():
    freq = {}  # layer -> {expert: count}
    for fn in ("route-freq.csv", "route-freq-nc25.csv"):
        p = os.path.join(ROOT, "phase1b", "results", fn)
        if not os.path.isfile(p):
            continue
        for r in csv.DictReader(open(p)):
            il, e, c = int(r["layer"]), int(r["expert"]), int(r["count"])
            freq.setdefault(il, {})[e] = freq.setdefault(il, {}).get(e, 0) + c
    return freq


def expert_bytes():
    """True per-expert (gate+up+down) bytes per layer from file-offset spans (brain)."""
    from titan_layer.brain import Brain
    from titan_layer import engine as eng
    b = Brain()
    b.load(eng.model_path())
    base = os.path.dirname(eng.model_path())
    byfile = collections.defaultdict(list)
    for t in b.tensors:
        byfile[os.path.basename(t.file)].append(t)
    true = {}
    for fn, ts in byfile.items():
        ts.sort(key=lambda t: t.offset)
        fsize = os.path.getsize(os.path.join(base, fn))
        for i, t in enumerate(ts):
            true[t.name] = (ts[i + 1].offset if i + 1 < len(ts) else fsize) - t.offset
    per = {}
    for il in range(64):
        tot = 0
        for kind in ("ffn_gate_exps", "ffn_up_exps", "ffn_down_exps"):
            nm = f"blk.{il}.{kind}.weight"
            if nm in true:
                tot += true[nm] // 256
        if tot:
            per[il] = tot
    return per


def main():
    budget_gib = float(sys.argv[1]) if len(sys.argv) > 1 else 2.6
    ncpu = int(sys.argv[2]) if len(sys.argv) > 2 else 25
    out_path = sys.argv[3] if len(sys.argv) > 3 else os.path.join(ROOT, "phase1b", "results", "slotmap.bin")
    freq = load_freq()
    eb = expert_bytes()
    budget = int(budget_gib * 1024 ** 3)
    # Per-layer groups (static patch forces one group/layer): bank per layer is
    # sized (K + n_zero + 1) slots; constructor derives K from --moe-cache-mib
    # budget split by host_bytes. Equal-K per layer with n_zero=8 overhead:
    sum_eb = sum(eb[il] for il in range(ncpu))
    K = int(budget * 0.97 / sum_eb) - 9
    K = max(K, 0)
    print(f"equal-K per layer: K={K} (sum_eb={sum_eb/1024**2:.1f} MiB/layer-set)")
    chosen = collections.defaultdict(list)
    used = 0
    for il in range(ncpu):
        ranked = sorted(freq.get(il, {}).items(), key=lambda kv: -kv[1])
        chosen[il] = [e for e, _c in ranked[:K]]
        used += len(chosen[il]) * eb[il]
    # coverage estimate
    tot_ids = sum(sum(freq[il].values()) for il in range(ncpu))
    hit_ids = sum(freq[il][e] for il in chosen for e in chosen[il])
    print(f"budget={budget_gib} GiB used={used/1024**3:.3f} GiB slots={sum(len(v) for v in chosen.values())} layers={ncpu}")
    for il in sorted(chosen):
        tot = sum(freq.get(il, {}).values())
        hit = sum(freq[il][e] for e in chosen[il])
        print(f"  blk.{il:<3} slots={len(chosen[il]):<3} cov={100*hit/max(tot,1):.1f}%")
    print(f"overall hit={100*hit_ids/max(tot_ids,1):.1f}%")
    with open(out_path, "wb") as f:
        f.write(struct.pack("<4sII", b"TSL1", ncpu, sum(len(v) for v in chosen.values())))
        for il in range(ncpu):
            ids = chosen.get(il, [])
            f.write(struct.pack("<ii", il, len(ids)))
            for e in ids:
                f.write(struct.pack("<i", e))
    print(f"wrote {out_path} ({os.path.getsize(out_path)} B)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
