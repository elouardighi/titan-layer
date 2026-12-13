"""Phase 1A analysis: normalized per-pass tables from instrumented CSVs + JSONs.
Writes phase1a/results/analysis.txt. Re-runnable, read-only inputs.
"""
import csv
import collections
import json
import os
import statistics

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KP = os.path.join(ROOT, "phase1a", "results", "kernel-profiling")
NAMES = {0: "MM quantize+setup", 1: "MM barrier", 2: "MM tiled", 3: "MM loop Q5K n1",
         4: "MM loop Q6K n1", 5: "MM loop other n1", 6: "MM loop Q5K n>1",
         7: "MM loop Q6K n>1", 8: "MM loop other n>1", 9: "MMID quantize",
         10: "MMID rowmap+barrier", 11: "MMID loop down Q5K tok<=8",
         12: "MMID loop Q6K tok<=8", 13: "MMID loop gate/up tok<=8",
         14: "MMID loop Q5K tok>8", 15: "MMID loop Q6K tok>8",
         16: "MMID loop other tok>8", 17: "MMID scale", 18: "MM scale"}


def load(p):
    tot = collections.defaultdict(float)
    cnt = collections.defaultdict(int)
    t0 = {}
    for r in csv.DictReader(open(p)):
        c = int(r["class"]); ms = float(r["total_ms"]); n = int(r["count"])
        tot[c] += ms; cnt[c] += n
        if int(r["thread"]) == 0:
            t0[c] = (ms, n)
    return tot, cnt, t0


def section(lines, label, path, forwards):
    tot, cnt, t0 = load(path)
    total = sum(t0.values().__iter__().__next__()[0] for _ in [0]) if False else sum(v[0] for v in t0.values())
    lines.append(f"\n== {label} (forwards={forwards}) ==")
    for c in sorted(t0):
        ms, n = t0[c]
        lines.append(f"  {NAMES.get(c, c):<34} t0/pass={ms/forwards:8.3f} ms  total_t0={ms:9.1f}  calls={n}")
    lines.append(f"  TOTAL thread0 MMID/pass = {total/forwards:.2f} ms")
    return total / forwards


def main():
    L = ["Phase 1A analysis (from instrumented CSVs)"]
    b = section(L, "BENCH ncols=1", os.path.join(KP, "bench-perf.csv"), 768)
    s = section(L, "SERVER ncols=4", os.path.join(KP, "server-perf.csv"), 130)
    down_B = 21 * 8 * 720896
    gateup_B = 21 * 8 * ((557056 * 8 + 589824 * 13) / 21) * 2
    L.append(f"\nbench bandwidth: down {down_B/1e6:.1f}MB/pass, gate/up {gateup_B/1e6:.1f}MB/pass")
    L.append(f"scaling ncols1->4 (thread0 loop): total MMID {s:.2f} vs {b:.2f} ms/pass (x{s/b:.2f})")
    bp = os.path.join(ROOT, "phase1a", "results", "baseline", "baseline.json")
    if os.path.isfile(bp):
        d = json.load(open(bp))
        L.append(f"\nbaseline TG256: {d['tg256_stats']} pass={d['pass_ms_from_tg_median']}ms")
    tp = os.path.join(ROOT, "phase1a", "results", "thread-analysis", "thread-tests.json")
    if os.path.isfile(tp):
        L.append(f"\nthread tests (last written; A/C in logs): {open(tp).read()[:400]}")
    out = "\n".join(L) + "\n"
    with open(os.path.join(ROOT, "phase1a", "results", "analysis.txt"), "w", encoding="utf-8") as f:
        f.write(out)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
