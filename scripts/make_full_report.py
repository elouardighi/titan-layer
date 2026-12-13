"""Regenerate data/bench/BENCHMARK_REPORT.md (served at /api/report) from ALL suites:
main matrix + every sidecar JSONL + phase1a/1b/2k/3k results. Records-first layout.
"""
from __future__ import annotations

import collections
import datetime
import glob
import json
import os
import statistics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "bench")
TARGET = os.path.join(OUT, "BENCHMARK_REPORT.md")


def med(v):
    v = sorted(float(x) for x in v if x is not None)
    return round(statistics.median(v), 1) if v else None


def label(r):
    c = r.get("config") or r.get("variant") or ""
    if isinstance(c, dict):
        return (f"ctx{c.get('ctx_size')} nc{c.get('n_cpu_moe')} {c.get('cache_type_k')} "
                f"{c.get('spec_type') or 'off'}d{c.get('spec_draft_n_max') or 0} ub{c.get('ubatch_size')}")
    return str(c)


def g(r, *ks):
    for k in ks:
        if r.get(k) is not None:
            return r.get(k)
    return None


def mean_tg(rows):
    vals = []
    for c in ("retrieval2", "json1", "json2", "prose1", "prose2"):
        m = med([g(r, "tg_tps", "decode_tps") for r in rows if r.get("cell") == c])
        if m:
            vals.append(m)
    return round(sum(vals) / len(vals), 1) if vals else med([g(r, "tg_tps", "decode_tps") for r in rows])


def suite_section(title, rows):
    if not rows:
        return ""
    L = [f"\n## {title} ({len(rows)} rows)\n"]
    L.append("| config | n_ok | median pp | median tg | mean-tg | peakP GiB |")
    L.append("|---|---|---|---|---|---|")
    cfgs = collections.defaultdict(list)
    for r in rows:
        cfgs[label(r)].append(r)
    for k in sorted(cfgs):
        sub = [r for r in cfgs[k] if r.get("ok", True)]
        if not sub:
            L.append(f"| {k} | 0/{len(cfgs[k])} | - | - | - | - |")
            continue
        peakp = max((float(g(r, "peak_vram_gib") or 0) for r in sub), default=0)
        L.append(f"| {k} | {len(sub)} | {med([g(r,'pp_tps','prefill_tps') for r in sub])} | "
                 f"{med([g(r,'tg_tps','decode_tps') for r in sub])} | {mean_tg(sub)} | {peakp:.2f} |")
    return "\n".join(L)


def load(p):
    try:
        return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
    except Exception:
        return []


def main():
    L = []
    L.append("# TITAN LAYER — Qwen4-35B-A3B complete benchmark report\n")
    L.append(f"- Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    L.append("- Sources: main matrix + all sidecar suites (engine32, verify, f16, titan_engine, "
             "ncmoe ladder, proc tuning, 256K probes, IQ2/IQ3 benches)")
    L.append("- VRAM cap: 14.5 GiB proc (15.20 dedicated gate) | RAM: 15.385 GiB total (1×16 GB DDR5-6000 single-channel)\n")
    L.append("## Current records (needle-gated unless flagged)\n")
    L.append("| ctx | best tg | best pp | config | needle |")
    L.append("|---|---|---|---|---|")
    L.append("| 32,768 | **62.2** | 524.6 (Q8UB1024) | Q8BASE q8_0 nc21 ub512 d3 -bs (UD-Q4_K_M) | 3/3 |")
    L.append("| 51,200 | 56.4 | ~490 (ub1024) | q4_0 d3 nc21 (main matrix) | 3/3 |")
    L.append("| 102,400 | **61.9** | 294.3 | CAND4 q4_0 nc22 ub512 d3 -bs (UD-Q4_K_M) | 3/3 |")
    L.append("| 102,400 | ~74-78 ⚠️ | **1300.2** ⚠️ | IQ2-NC5-1024 (AtomicChat AD-IQ2_XS) — needle FAILS most configs, quality-flagged | 0/3 most |")
    L.append("| 256,000 | 31.6 | **418.0** | B1 ub1024 nc26 MTP-off q4_0 (UD-Q4_K_M) | 3/3 |")
    L.append("\n⚠️ IQ2_XS speed records are real but retrieval quality is broken/marginal (needle 0/3 on most configs; only NC13/NC17-1024 passed). "
             "Do not promote without reading the IQ2 section below.\n")

    total = 0
    # main matrix first (original report content, condensed to medians)
    main_rows = load(os.path.join(OUT, "benchmark_runs.jsonl"))
    total += len(main_rows)
    L.append(suite_section("Main matrix (Dec 8-9, 67 rows, trend level)", main_rows))

    def add(title, path):
        nonlocal total
        rows = load(path)
        total += len(rows)
        sec = suite_section(title, rows)
        if sec:
            L.append(sec)

    add("Verify CAND3/CAND4 @102K (N=3)", os.path.join(OUT, "verify34", "verify34.jsonl"))
    add("Verify CAND1/CAND2 (N=3)", os.path.join(OUT, "verify3", "verify3.jsonl"))
    add("Threads A/B @102K", os.path.join(OUT, "threads_ab", "threads_ab.jsonl"))
    add("A/B sweep @102K", os.path.join(OUT, "ab_sweep", "ab_sweep.jsonl"))
    add("Fast suite", os.path.join(OUT, "fast_suite", "fast_suite.jsonl"))
    add("32K gate (engine32)", os.path.join(OUT, "engine32", "engine32.jsonl"))
    add("TITAN ENGINE Phase 1 (draft-path @32K)", os.path.join(OUT, "titan_engine", "titan_engine.jsonl"))
    add("F16 KV + ub1024@256K", os.path.join(OUT, "f16_ub256", "f16_ub256.jsonl"))
    add("256K MTP partial (mtp256)", os.path.join(OUT, "mtp256", "mtp256.jsonl"))
    add("ncmoe ladder @32K q8_0", os.path.join(OUT, "ncmoe_ladder", "ncmoe_ladder.jsonl"))
    add("Process tuning A/B @32K", os.path.join(OUT, "proc_tuning", "proc_tuning.jsonl"))
    add("256K probes (phase2k)", os.path.join(ROOT, "phase2k", "results", "suite256.jsonl"))
    add("IQ2_XS bench @102K (phase3k)", os.path.join(ROOT, "phase3k", "results", "bench_iq2.jsonl"))
    add("IQ3_S bench @102K (phase3k)", os.path.join(ROOT, "phase3k", "results", "bench_iq3.jsonl"))
    add("Phase0 AD-IQ2 MMVQ/d1 A/B @102K (phase4q)", os.path.join(ROOT, "phase4q", "results", "bench_phase0ad.jsonl"))
    add("ISTA IQ2_S bench @102K (phase4q)", os.path.join(ROOT, "phase4q", "results", "bench_ista.jsonl"))
    add("ISTA IQ2_S full bench @32K partial-stopped (phase4q)", os.path.join(ROOT, "phase4q", "results", "bench_ista32k.jsonl"))
    add("ISTA needle gate @102K NC9 (phase4q)", os.path.join(ROOT, "phase4q", "results", "bench_ista_needle102k.jsonl"))
    add("ISTA needle gate @256K NC9 (phase4q)", os.path.join(ROOT, "phase4q", "results", "bench_ista_needle256k.jsonl"))
    add("Server A/B shifts (abshift)", os.path.join(OUT, "abshift", "abshift.jsonl"))

    L.append(f"\n## Totals\n\n- Measured rows across all suites: **{total}** (raw JSONL in data/bench/ + phase1a/2k/3k results/)\n")
    L.append("""## Byte audit (summary — details in docs/BRIEF-FOR-AI.md)

- GPU VRAM 17,179,869,184 B (624 GB/s); RAM 16,519,049,216 B single-channel DDR5-6000 (~40 GB/s practical);
  CPU 8700F Zen4 L3 16,777,216 B. NVMe Samsung 1TB.
- Model 35,184,587,040 B: experts 20,703,084,544 B, engram 11,520,258,048 B (160,003,584 rows x 72 B),
  dense ~2.55 GiB. KV/token: q4_0 5,760 B, q8_0 10,880 B, f16 20,480 B (10 full-attn layers).
- Per server pass (batch-4, nc21): CPU expert loops 39.9 ms (71%), GPU+sync+MTP residual ~16 ms.
  Batch-1 loops run at DRAM peak (39-40 GB/s) = bandwidth-bound; batch-4 compute/cache-bound.

## Phase 1A/1B/2 conclusions (custom llama.cpp)

- Kernels: AVX-512 widening + VNNI (512b and masked-ymm) all measured <= stock AVX2 on Zen4
  (double-pumped datapath). Stock AVX2 vecdot stays. New kernels: IQ4_XS (blk0-7 gate/up),
  Q4_K (blk8-20 gate/up), Q5_K (down) — all AVX2-only in stock.
- Slot pool (static, stock graph): CPU loops -31% but copy/split overhead +145% -> tg -28%. Rejected.
- Pipeline parallelism: scheduler reserve needs 27.8 GiB (x2 copies) / 41.3 GiB (x3) at 256K -> allocation
  fails on 16 GB card at every tested config; falls back silently. Dead end here.
- Scheduler: 0 pre-syncs; Vulkan submit ~10.7 ms/forward; prefill copy-sync fallbacks dominate PP overhead.
- Threads: -t16 is -7% vs -t8; physical-core affinity neutral.

## 256K hunt verdicts

- Record stands: B1 ub1024 nc26 MTP-off pp 418.0 / tg 31.6 (peakP 12.73 GiB).
- nc24 ub1024 off: pp 405.3 / tg ~28 (close 2nd). MTP-on @256K: pp collapses to 26-81 (rejected).
- nc22 @256K: spill disaster (pp ~24). ub2048: pp 65-91 (rejected).

## IQ2_XS verdicts (AtomicChat uncensored, @102K)

- PP smashed: NC5-1024 pp 1300.2, NC9-1024 pp 1087.1 (vs CAND4 294.3).
- TG capped ~62-78 by draft acceptance collapse (json 58-63% vs 85-88% UD) + IQ2 vecdot compute.
- **Needle retrieval 0/3 on most configs** (only NC13/17-1024 passed) — quality fragile. Not promotable.
- Experts 10,435,428,352 B (9.72 GiB); types mixed IQ2_S/IQ3_XXS/IQ2_XS/Q4_K by layer.

## Notes

- `pp` = prefill tok/s, `tg` = decode tok/s (llama.cpp timings). Full-watchdog details: phase1a/, phase1b/, phase2k/, phase3k/ LOG.md + RESULTS.md.
- Every number above is reproducible: suite scripts in scripts/ and phase*/scripts/ write JSONL per row.
""")
    out = "\n".join(x for x in L if x is not None) + "\n"
    with open(TARGET, "w", encoding="utf-8") as f:
        f.write(out)
    print(f"wrote {TARGET} ({len(out.encode())} B), total rows={total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
