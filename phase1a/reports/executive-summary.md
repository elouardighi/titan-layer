# Phase 1A Executive Summary

Custom llama.cpp b13016 build (fac2b15, native AVX-512 CPU variant + Vulkan),
Qwen4-35B-A3B UD-Q4_K_M, nc21 q8_0 (Q8BASE shape). Production untouched.
Instrumentation: per-thread timers in `mul_mat`/`mul_mat_id` (ggml-cpu.c,
branch phase1a-perf), measured overhead **0.0%** (tg 35.07 = baseline median).

## Headline numbers

| measurement | value |
|---|---|
| Baseline TG256 (llama-bench, 5× -r3) | **35.07 tok/s** median (34.43–35.36, std 0.32) → pass **28.51 ms** |
| Baseline PP2048 | 282.97 tok/s median (280.31–287.71) |
| Bench CPU expert loops (ncols=1) | down Q5_K 3.08 + gate/up 4.84 = **7.91 ms/pass** (thread0), at **39.4 / 40.1 GB/s** = DRAM peak |
| Server CPU expert loops (ncols=4) | down 16.76 + gate/up 22.74 = **39.49 ms/pass** = **71% of the 55.8 ms pass** |
| Server pass (historical Q8BASE) | **53.4–54.5 ms, constant across all cells** |
| GPU util in decode window | median **43%** (GPU starved) |
| Threads | -t8: 35.55 · -t8+affinity: 35.58 · **-t16: 33.04 (−7%)** |

## Answers (spec §15)

1. **Dominant CPU bottleneck:** expert vecdot loops in `mul_mat_id`
   (`ggml_vec_dot_q5_K_q8_K` for down; `ggml_vec_dot_iq4_xs_q8_K` /
   `ggml_vec_dot_q4_K_q8_K` for gate/up). 28% of bench pass, 71% of server pass.
2. **Q5_K down share:** 38.2% of CPU expert-loop time (bench), 42.0% (server).
3. **Gate/up share:** 60.0% (bench), 57.0% (server) — IQ4_XS (blk0–7) + Q4_K (blk8–20).
4. **Dequantization overhead:** activation quantize+rowmap+barrier+scale ≈ 2% of MMID
   time. Weight dequant is fused inside vecdot (cannot split without PMU); at ncols=1 the
   loops are DRAM-bound (39–40 GB/s achieved = single-channel practical peak), so
   unpack-instruction cost is hidden under memory waits there.
5. **Synchronization:** measured MMID barriers are tiny (0.09 ms/token bench,
   0.26 ms/pass server). Graph-level CPU↔GPU sync lives in the residual
   (bench ~20 ms, server ~16 ms incl. GPU execution itself).
6. **Memory-bandwidth-bound?** At ncols=1 (llama-bench): **yes, proven** (both loops at
   39–40 GB/s). At ncols=4 (server spec verification): **no** — DRAM-once equivalent
   7.2/8.5 GB/s, i.e. compute/cache-bound. Any kernel win must be validated server-side.
7. **16 threads vs 8:** 16 is worse (33.04 vs 35.55 tg, −7%). Physical-core affinity
   (0x5555) is neutral (35.58 vs 35.55).
8. **GPU waits for CPU?** Yes — predominantly. Server CPU loops are 71% of pass time;
   GPU util median 43% in decode window (GPU starved).
9. **CPU waits for GPU?** Yes, secondarily — between graph segments; threads idle-wait
   during GPU dense/volcan work (part of the ~16–20 ms residual).
10. **28.5 ms vs 53–55 ms:** bench = batch-1, no draft (pass = 1 token).
    Server = batch-4 verification passes (1+3 draft). Measured CPU loops scale
    8.06 → 39.89 ms (4.95× for 4× columns, slight superlinearity from cache pressure).
    Pass time is acceptance-independent, hence constant 53.4–54.5 ms historically.
    Full analysis: reports/timing-discrepancy.md.
11. **First function to optimize:** gate/up vecdot pair —
    `ggml_vec_dot_iq4_xs_q8_K` (quants.c:4133) and `ggml_vec_dot_q4_K_q8_K`
    (quants.c:2167) — largest slice (57–60% of CPU loops), AVX2-only today.
    Then `ggml_vec_dot_q5_K_q8_K` (quants.c:2345, down). All three lack AVX-512
    variants; MSVC /arch:AVX512 does not define __AVX512VNNI__ (arch_probe.txt),
    so VNNI needs explicit macro enablement + runtime dispatch guard.
12. **Maximum plausible improvement (EST, from measured splits):**
    AVX-512 vecdot (2× loop compute): server MMID 39.9 ms — memory floor at batch-4
    ≈ 315 MB @ ~40 GB/s ≈ 7.9 ms, compute/cache portion ≈ 32 ms → halving saves
    ~16 ms → pass 55.8→~40 ms (synthetic tg 72→~97; production 62.2→~80–84 EST).
    Bench tg gains ~0–5% (bandwidth-bound). Dual-channel RAM: bench loops halve
    (tg +~17%), server pass −5–7 ms. Combined EST: production ~85–95 tg.
    100+ production additionally needs the ~16 ms residual cut (overlap) or fewer
    CPU bytes (slot pool / quant). No config lever remains >10%.

## Recommendation

**PROCEED WITH CUSTOM ZEN 4 KERNEL.** Evidence: all three CPU expert kernels are
AVX2-only; the production (batch-4) path is compute/cache-bound with loops at 71%
of pass time; instrumentation overhead is 0.0%, so A/B validation is clean.
Second priority: CPU/GPU overlap (residual ~16 ms/pass, GPU util 43%).
Parallel hardware note: dual-channel RAM (32 GB) is the cheapest certain gain for
the bandwidth-bound bench path and pagecache pressure.

## Limitations (no fabricated data)

- WPR/ETW traces could not be captured (admin required, error 0xc5585011);
  fallback = ggml instrumentation + performance counters (documented in results/wpr/).
- The repack.cpp extra path (prefill; some decode forwards) bypasses the
  instrumented ggml-cpu.c functions — coverage: bench tg fully, server decode ~82%.
- No hardware PMU counters (cache misses, stall cycles) without VTune/admin ETW;
  bandwidth conclusions come from measured bytes/time, not PMU events.
- Elementwise/engram CPU ops (silu, add_id, get_rows) are inside the residual,
  not separately timed in v1 instrumentation.
