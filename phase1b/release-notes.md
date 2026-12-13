## TITAN custom llama.cpp b13016 — Phase 1A/1B/2 experiments

Source: ggml-org/llama.cpp at tag **b13016** (`fac2b15`), branch `phase1a-perf`.
Patches: `patches/llama-b13016-phase1b/` in the repo (3 patches, apply in order).
Full evidence: `TITAN-COMPLETE-REPORT.md`, `phase1a/reports/`, `phase1b/RESULTS.md`.

### What's inside

- **ggml-cpu.c**: per-thread timers for mul_mat/mul_mat_id (by phase/type/batch class,
  CSV via `GGML_PERF_OUT`, 0.0% measured overhead) + routing-frequency profiler
  (`LLAMA_ROUTE_OUT`).
- **ggml-backend.cpp**: scheduler split timers (submit/wait/copy by backend,
  `GGML_SCHED_OUT`), copy-path counters, `GGML_SCHED_COPIES` override.
- **arch/x86/quants.c**: AVX-512 widened Q4_K/IQ4_XS vecdot (permutex2var deinterleave),
  VNNI dpbusd variants (512-bit and masked-EVEX ymm; runtime CPUID guard,
  `GGML_NO_VNNI=1` kill-switch). **All measured slower than stock AVX2 on Ryzen 7 8700F** —
  kept behind guards for A/B. Set `GGML_NO_VNNI=1` for stock-equivalent kernels.
- **llama-moe-cache.cpp**: static slot pool (`LLAMA_MOE_CACHE_STATIC=<slotmap.bin>`):
  fixed per-layer expert->slot assignments preloaded once, no per-token uploads.
  Measured **-28% tg** (graph fragmentation tax) — rejected as-is, design in `phase1b/SLOTPOOL-DESIGN.md`.
- **llama-context.cpp**: env-gated pipeline-parallelism relaxation
  (`GGML_PIPELINE_PARALLEL=1`). Cannot engage on 16 GB: parallel reserve needs
  27.8-41.3 GiB compute buffers at 256K -> allocation fails -> fallback.

### Measured verdicts (server-mode batch-4, needle-gated)

| variant | tg_long | vs stock 73.00 |
|---|---|---|
| stock AVX2 (build-b13016) | 73.00 | — |
| AVX-512 maddubs widened | 69.74 | -4.5% |
| AVX-512 VNNI dpbusd | 64.14 | -12% |
| ymm masked-EVEX VNNI | 68.77 | -6% |
| static slot pool @nc25 | 45.18 (vs 62.68 plain) | -28% |

Production TITAN LAYER still ships stock b13016. This build is the research artifact.
