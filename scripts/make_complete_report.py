"""Build TITAN-COMPLETE-REPORT.md: every test, every llama.cpp modification,
what we reached, what's coming. Source data: all suite JSONLs + git history.
Writes repo-root TITAN-COMPLETE-REPORT.md and a copy to Downloads.
"""
from __future__ import annotations

import collections
import datetime
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import make_full_report as mfr  # noqa: E402

OUT_DIR = ROOT


def git(args):
    return subprocess.run(["git", "-C", os.path.join(ROOT, "vendor", "llama.cpp-src-b13016")] + args,
                          capture_output=True, text=True, timeout=120).stdout.strip()


def suite_block(title, path):
    rows = mfr.load(path)
    sec = mfr.suite_section(title, rows)
    return sec, len(rows)


def main():
    L = []
    L.append("# TITAN LAYER — Complete Report (all tests, all modifications, status, next)\n")
    L.append(f"- Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    L.append("- Hardware: Ryzen 7 8700F (Zen 4, 8c/16t), RX 7800 XT 16 GiB GDDR6 (624 GB/s), "
             "1x16 GB DDR5-6000 single-channel (16,519,049,216 B), Samsung 1 TB NVMe, Windows 11")
    L.append("- Models: Qwen4-35B-A3B UD-Q4_K_M (Unsloth, current production) + AtomicChat uncensored IQ2_XS/IQ3_S (tested)")
    L.append("- Runtime: stock llama.cpp b13016 Vulkan (production) + custom branch phase1a-perf (experiments)\n")

    L.append("""## 1. Current records (needle-gated unless flagged)

| ctx | best tg | best pp | config | needle |
|---|---|---|---|---|
| 32,768 | **62.2** | 524.6 (Q8UB1024) | Q8BASE q8_0 nc21 ub512 d3 -bs (UD-Q4_K_M) | 3/3 |
| 51,200 | 56.4 | ~490 (ub1024) | q4_0 d3 nc21 (main matrix) | 3/3 |
| 102,400 | **61.9** | 294.3 | CAND4 q4_0 nc22 ub512 d3 -bs (UD-Q4_K_M) — **production default** | 3/3 |
| 102,400 | ~74-78 ⚠️ | **1300.2** ⚠️ | IQ2-NC5-1024 (AtomicChat AD-IQ2_XS) — needle FAILS most configs | 0/3 most |
| 102,400 | 45.7 (IQ3 best) | 665.9 | IQ3-NC17-1024 (AtomicChat AD-IQ3_S) — needle ✓ where it fits | 3/3 |
| 256,000 | 31.6 | **418.0** | B1 ub1024 nc26 MTP-off q4_0 (UD-Q4_K_M) | 3/3 |

⚠️ IQ2_XS speed records are real but retrieval quality is broken/marginal (needle
0/3 on most configs; only NC13/NC17-1024 passed). Not promotable.
⚠️ AtomicChat uncensored builds (any quant) show draft acceptance ~60% vs UD 85-88% —
the abliteration edit itself degrades MTP drafting. See section 7.
""")

    total = 0
    blocks = [
        ("Main matrix (Dec 8-9, trend level)", os.path.join(ROOT, "data", "bench", "benchmark_runs.jsonl")),
        ("Verify CAND3/CAND4 @102K (N=3)", os.path.join(ROOT, "data", "bench", "verify34", "verify34.jsonl")),
        ("Verify CAND1/CAND2 @102K (N=3)", os.path.join(ROOT, "data", "bench", "verify3", "verify3.jsonl")),
        ("Threads A/B @102K", os.path.join(ROOT, "data", "bench", "threads_ab", "threads_ab.jsonl")),
        ("A/B sweep @102K", os.path.join(ROOT, "data", "bench", "ab_sweep", "ab_sweep.jsonl")),
        ("Fast suite", os.path.join(ROOT, "data", "bench", "fast_suite", "fast_suite.jsonl")),
        ("32K gate (engine32)", os.path.join(ROOT, "data", "bench", "engine32", "engine32.jsonl")),
        ("TITAN ENGINE Phase 1 draft-path @32K", os.path.join(ROOT, "data", "bench", "titan_engine", "titan_engine.jsonl")),
        ("F16 KV + ub1024@256K", os.path.join(ROOT, "data", "bench", "f16_ub256", "f16_ub256.jsonl")),
        ("256K MTP partial (mtp256)", os.path.join(ROOT, "data", "bench", "mtp256", "mtp256.jsonl")),
        ("ncmoe ladder @32K q8_0", os.path.join(ROOT, "data", "bench", "ncmoe_ladder", "ncmoe_ladder.jsonl")),
        ("Process tuning A/B @32K", os.path.join(ROOT, "data", "bench", "proc_tuning", "proc_tuning.jsonl")),
        ("256K probes (phase2k)", os.path.join(ROOT, "phase2k", "results", "suite256.jsonl")),
        ("IQ2_XS bench @102K (phase3k)", os.path.join(ROOT, "phase3k", "results", "bench_iq2.jsonl")),
        ("IQ3_S bench @102K (phase3k, partial)", os.path.join(ROOT, "phase3k", "results", "bench_iq3.jsonl")),
        ("Phase0 AD-IQ2 MMVQ/d1 A/B @102K (phase4q)", os.path.join(ROOT, "phase4q", "results", "bench_phase0ad.jsonl")),
        ("ISTA IQ2_S bench @102K (phase4q)", os.path.join(ROOT, "phase4q", "results", "bench_ista.jsonl")),
        ("ISTA IQ2_S full bench @32K partial-stopped (phase4q)", os.path.join(ROOT, "phase4q", "results", "bench_ista32k.jsonl")),
        ("ISTA needle gate @102K NC9 (phase4q)", os.path.join(ROOT, "phase4q", "results", "bench_ista_needle102k.jsonl")),
        ("ISTA needle gate @256K NC9 (phase4q)", os.path.join(ROOT, "phase4q", "results", "bench_ista_needle256k.jsonl")),
        ("Server A/B shifts (abshift)", os.path.join(ROOT, "data", "bench", "abshift", "abshift.jsonl")),
    ]
    L.append("\n## 2. All tests, from day one (per-config medians)\n")
    appendix_src = []
    for title, path in blocks:
        rows = mfr.load(path)
        appendix_src.append((title, rows))
        sec = mfr.suite_section(title, rows)
        total += len(rows)
        if sec:
            L.append(sec)
    L.append(f"\n- **Total measured rows: {total}**\n")

    L.append("""## 3. Byte audit (why the numbers are what they are)

- GPU VRAM 17,179,869,184 B @ 624 GB/s peak; RAM 16,519,049,216 B single-channel DDR5-6000
  (~40 GB/s practical); CPU L2 8,388,608 B, L3 16,777,216 B; NVMe Samsung 1 TB.
- Model 35,184,587,040 B: experts 20,703,084,544 B (41 layers x 256 experts, topk 8,
  avg 1,972,474 B/expert), engram/per-layer-token-embd 11,520,258,048 B
  (160,003,584 rows x 72 B), dense ~2.55 GiB. Expert types by layer (UD recipe):
  gate/up IQ4_XS blk0-7, Q4_K blk8-31, Q5_K blk32+; down Q5_K (blk32-39 Q6_K).
- KV/token (10 full-attn layers): q4_0 5,760 B, q8_0 10,880 B, f16 20,480 B.
- Per server pass (batch-4 verification, nc21): CPU expert loops 39.9 ms (71%),
  GPU+sync+MTP residual ~16 ms. Batch-1 loops run at DRAM peak (39-40 GB/s);
  batch-4 is compute/cache-bound. Single-stream 100 tg needs pass <= ~35 ms.
- RAM structural limits: experts 19.28 GiB + engram 10.73 GiB > 15.385 GiB RAM;
  VRAM: all experts (19.28 GiB) > 16 GiB card. Pagecache thrash cliffs measured
  at nc<=19 (spill), nc>=23 (more CPU work), F16 KV (needs nc26-28).
""")

    L.append("\n## 4. llama.cpp modifications (custom branch phase1a-perf, local only — never pushed)\n")
    L.append("Clone: `vendor/llama.cpp-src-b13016` at tag **b13016** (fac2b15), branch `phase1a-perf`. "
             "Production binary (`vendor/llama.cpp/b13016`) is untouched stock.\n")
    L.append("### Commits\n\n```\n" + git(["log", "--oneline", "b13016..HEAD"]) + "\n```\n")
    L.append("### Diff vs b13016 (working tree, incl. uncommitted)\n\n```\n" + git(["diff", "--stat", "b13016"]) + "\n```\n")
    L.append("""### What each change is and its measured verdict

1. **ggml-cpu.c — perf instrumentation** (mul_mat/mul_mat_id per-thread timers by op phase,
   tensor type and batch class; CSV via GGML_PERF_OUT; signal+periodic dump).
   Overhead measured 0.0%. **Kept** (profiling infrastructure, env-gated dump).
2. **ggml-cpu.c — routing profiler** (per-layer expert histograms via LLAMA_ROUTE_OUT; used for slot pool).
3. **ggml-backend.cpp — scheduler timers** (per-split submit/wait/copy by backend; GGML_SCHED_OUT)
   + copy-path counters + GGML_SCHED_COPIES override. **Kept** (env-gated).
4. **arch/x86/quants.c — AVX-512 vecdot** for Q4_K and IQ4_XS (512-bit widening via
   permutex2var deinterleave; bug found+fixed: 64B widening broke nibble pairing).
   **Measured slower** (Zen4 double-pump + permute overhead). Disabled by guards.
5. **arch/x86/quants.c — VNNI vecdot** (512-bit dpbusd; masked-EVEX ymm dpbusd/dpbssd-via-sign-trick;
   runtime CPUID guard + GGML_NO_VNNI kill-switch; __AVX512VNNI__ enabled in TU).
   **Measured slower** than stock AVX2 (masked EVEX + double-pump). Disabled by env/guard.
   MSVC gaps worked around: _mm512_set_m128i / inserti128 / sign_epi8-512 / insertf32x8 missing;
   _mm256_dpbusd emits VEX (AVX-VNNI, absent on 8700F) -> masked EVEX forms used.
6. **src/llama-moe-cache.cpp — static slot pool** (env LLAMA_MOE_CACHE_STATIC: file-loaded
   per-layer expert->slot assignments, one-time preload in copy(), per-layer groups,
   static cpu_map). **Measured -28% tg** (copy/split fragmentation 187s vs 31.7s). Rejected as-is.
7. **src/llama-context.cpp — pipeline parallelism gate** (env GGML_PIPELINE_PARALLEL relaxes
   n_devices>1 and tensor-override exclusions). **Cannot engage**: scheduler reserve needs
   27.8 GiB (x2 copies) / 41.3 GiB (x3) compute buffers at 256K -> allocation fails -> fallback.
8. **TITAN-side (not llama.cpp)**: engine.py post-spawn OS tuning (affinity 0x5555 verified,
   priority, WS-lock) — measured neutral, default OFF; bench_monitor Remote suites;
   Brain warming/placement; bench harnesses (scripts/, phase*/scripts/).

### Kernel verdict summary

All SIMD variants (AVX-512 widening, VNNI-512, masked-ymm VNNI) measured <= stock AVX2
in server-mode batch-4 (the production path). Stock AVX2 vecdot remains fastest on this
8700F. Every variant is correctness-gated (needle) and left in tree behind guards for A/B.
""")

    L.append("""## 5. What we reached (chronology)

- **Dec 8-9 — Main matrix (67 runs):** CAND4 promoted (102K q4_0 nc22 d3 -bs: tg 61.9).
  MTP d3 > d2 > off (1.85x json). tb8 > tb16. 1M ctx fails. 256K stable (229/28.9).
- **Dec 9-10 — Verify + threads + A/B sweep:** CAND4 confirmed N=3. ub1024 = prefill only.
- **Dec 10 — 32K gate (111 rows):** Q8BASE tg 62.2 (best 32K), Q8UB1024 pp 524.6.
  moe-cache collapse (15.7), batching rejected (22-26 agg).
- **Dec 10 — Phase 1 draft-path:** dub256/poll100/psplit25 all <=56.3 < 62.2. No-promote.
- **Dec 10-11 — F16 + ub1024@256K:** ub1024@256K pp 252->418 (+66%, stable). F16 needs nc26-28.
- **Dec 11 — TITAN ENGINE Phase 1A (profiling):** CPU loops 71% of server pass; batch-1
  DRAM-bound (39-40 GB/s); batch-4 compute-bound. 28.5ms vs 54ms discrepancy = batch size.
  Threads: -t16 -7%, affinity neutral. GPU util 43% decode window.
- **Dec 11 — Phase 1B kernels:** 4 SIMD variants all <= stock (details section 4). Slot pool -28%.
  Pipeline parallelism: reserve allocation impossible on 16 GB at useful configs.
- **Dec 11-12 — 256K hunt:** record stands B1 pp418/tg31.6. nc24 close 2nd (405/28).
  MTP-on@256K catastrophic (pp 26-81). ub2048 pp 65-91. nc22 spill disaster.
- **Dec 12-13 — IQ2_XS (AtomicChat uncensored):** PP records smashed (1300 @NC5-1024),
  tg ~74-78 best, BUT retrieval needle 0/3 on most configs + acceptance ~60%. Not promotable.
- **Dec 13 — IQ3_S:** needle ✓ where it fits, best NC17-1024 pp665.9/tg45.7; nc<=13 spills.
  Acceptance also ~62% (abliteration effect, not quant). Partial run (chain timeout).

## 6. Hard limits (measured, do not retry)

- All experts in VRAM impossible (19.28 GiB > 16 GiB). Working set in RAM impossible
  (experts 19.28 + engram 10.73 > 15.385 GiB). CUDA paths unavailable (AMD card).
- Stock --moe-cache-mib: tg collapse (fragmentation/uploads). Batching: aggregate worse.
- SIMD widening/VNNI on Zen4 via MSVC: 4 variants measured <= stock AVX2.
- Pipeline parallelism: reserve needs 27.8-41.3 GiB buffers at 256K -> alloc fail -> fallback.
- MTP-on @256K with ub1024: pp collapses 405->26-81 (spill/draft overhead). ub2048: pp 65-91.

## 7. What's coming (next steps, in order)

1. **Requantize OUR UD-Q4_K_M weights to IQ2_S/IQ3_S experts** (llama-quantize, same weights):
   acceptance should stay ~85% (vs AtomicChat 62%) while expert bytes drop ~50%.
   EST tg 90-105 @102K if acceptance holds. Steps: check llama-quantize flags for per-tensor
   type control -> quantize experts only -> bench matrix (needle-gated) vs CAND4/Q8BASE.
2. **Async GPU->CPU copies** (pinned staging in ggml-vulkan cpy_tensor_async host-dst path):
   removes 5,824 sync-copy fallbacks measured in test runs; PP-focused gain EST +5-15% @256K.
3. **Fused slot-pool op** (research): single-dispatch hit/miss mul_mat_id to avoid the
   fragmentation tax that killed static slots (-28%). EST pass ~41-46 ms if solved.
4. **Hardware (your call):** 32 GB dual-channel RAM — bench loops are DRAM-bound
   (39-40 GB/s single-channel); dual-channel ~2x bandwidth + pagecache headroom.
5. Finish IQ3_S bench matrix (NC9-512 config pending) only if requantize path stalls.

Promotion gates (unchanged): N=3 medians beat tier baseline, needle 3/3, proc VRAM <=14.5 GiB,
valid JSON outputs, 102K CAND4 revalidation before any default change.

## 8. Where everything lives

- This file: TITAN-COMPLETE-REPORT.md (repo root) — also served sections via Remote /api/report
- Raw data: data/bench/**/*.jsonl (main suites), phase1a/results/, phase2k/results/, phase3k/results/
- Docs: README.md, REPRODUCE.md, docs/BRIEF-FOR-AI.md, docs/TITAN-100TPS.md,
  docs/TITAN-CPU-GPU-PATH.md, docs/TITAN-ENGINE-AUDIT.md, phase1a/reports/, phase1b/RESULTS.md
- Custom llama.cpp: vendor/llama.cpp-src-b13016 branch phase1a-perf (local commits, NOT pushed);
  builds: vendor/build-b13016 (stock-equivalent), vendor/build-perf (instrumented+experiments)
""")

    # Appendix: every measured row, full evidence
    L.append("\n## Appendix — every measured row (full results, start to now)\n")
    for title, rows in appendix_src:
        if not rows:
            continue
        L.append(f"\n### {title} ({len(rows)} rows)\n")
        L.append("| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |")
        L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")

        def _srt(r):
            return (mfr.label(r), r.get("pass") or 0, r.get("cell") or r.get("workload") or "")

        for r in sorted(rows, key=_srt):
            ts = r.get("ts")
            tss = datetime.datetime.fromtimestamp(ts).strftime("%m-%d %H:%M") if isinstance(ts, (int, float)) else "?"
            L.append(f"| {tss} | {mfr.label(r)} | {r.get('pass', '-')} | {r.get('cell') or r.get('workload', '-')} | "
                     f"{mfr.g(r, 'pp_tps', 'prefill_tps')} | {mfr.g(r, 'tg_tps', 'decode_tps')} | {mfr.g(r, 'accept_pct')} | "
                     f"{mfr.g(r, 'peak_vram_gib')} | {mfr.g(r, 'peak_ram_gib')} | {mfr.g(r, 'pages_in_s', 'pages_input_per_sec')} | "
                     f"{mfr.g(r, 'needle_found')} | {r.get('ok', True)} |")
    L.append(f"\nTotal rows in appendix: {total}\n")

    out = "\n".join(L) + "\n"
    target = os.path.join(OUT_DIR, "TITAN-COMPLETE-REPORT.md")
    with open(target, "w", encoding="utf-8") as f:
        f.write(out)
    dl = os.path.join(os.path.expanduser("~"), "Downloads", "TITAN-COMPLETE-REPORT.md")
    try:
        with open(dl, "w", encoding="utf-8") as f:
            f.write(out)
    except Exception as e:
        print(f"downloads copy failed: {e}")
    print(f"wrote {target} ({len(out.encode())} B), rows={total}, copy={dl}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
