# TITAN LAYER — Complete Report (all tests, all modifications, status, next)

- Generated: 2026-12-13 19:49:10
- Hardware: Ryzen 7 8700F (Zen 4, 8c/16t), RX 7800 XT 16 GiB GDDR6 (624 GB/s), 1x16 GB DDR5-6000 single-channel (16,519,049,216 B), Samsung 1 TB NVMe, Windows 11
- Models: Qwen4-35B-A3B UD-Q4_K_M (Unsloth, current production) + AtomicChat uncensored IQ2_XS/IQ3_S (tested)
- Runtime: stock llama.cpp b13016 Vulkan (production) + custom branch phase1a-perf (experiments)

## 1. Current records (needle-gated unless flagged)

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


## 2. All tests, from day one (per-config medians)


## Main matrix (Dec 8-9, trend level) (67 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| ctx102400 nc20 q4_0 offd0 ub512 | 5 | 46.3 | 33.3 | 33.3 | 13.67 |
| ctx102400 nc21 q8_0 offd0 ub512 | 5 | 42.6 | 32.4 | 32.4 | 13.92 |
| ctx102400 nc22 q4_0 draft-mtpd2 ub512 | 2 | 39.6 | 44.5 | 44.5 | 14.07 |
| ctx102400 nc22 q4_0 draft-mtpd3 ub512 | 2 | 40.9 | 51.6 | 51.6 | 14.07 |
| ctx102400 nc23 q8_0 draft-mtpd2 ub512 | 2 | 38.1 | 44.8 | 44.8 | 14.31 |
| ctx102400 nc23 q8_0 draft-mtpd3 ub512 | 2 | 37.2 | 47.4 | 47.4 | 14.31 |
| ctx1048576 nc41 q8_0 offd0 ub512 | 0/1 | - | - | - | - |
| ctx153600 nc21 q4_0 offd0 ub512 | 1 | 247.5 | 27.9 | 27.9 | 13.62 |
| ctx153600 nc22 q8_0 offd0 ub512 | 3 | 38.2 | 28.2 | 28.2 | 14.21 |
| ctx204800 nc21 q4_0 offd0 ub512 | 3 | 40.0 | 30.8 | 30.8 | 14.04 |
| ctx204800 nc24 q8_0 offd0 ub512 | 3 | 37.0 | 28.8 | 28.8 | 14.07 |
| ctx256000 nc22 q4_0 offd0 ub512 | 1 | 229.1 | 28.9 | 28.9 | 14.16 |
| ctx256000 nc27 q8_0 offd0 ub512 | 1 | 191.2 | 26.1 | 26.1 | 13.57 |
| ctx32768 nc19 q4_0 offd0 ub512 | 5 | 45.9 | 34.4 | 34.4 | 13.58 |
| ctx32768 nc19 q8_0 offd0 ub512 | 5 | 49.7 | 34.1 | 34.1 | 13.81 |
| ctx32768 nc21 q4_0 draft-mtpd2 ub512 | 2 | 42.6 | 46.9 | 46.9 | 13.56 |
| ctx32768 nc21 q4_0 draft-mtpd3 ub512 | 2 | 42.3 | 45.5 | 45.5 | 13.56 |
| ctx32768 nc21 q8_0 draft-mtpd2 ub512 | 2 | 41.5 | 49.3 | 49.3 | 13.78 |
| ctx32768 nc21 q8_0 draft-mtpd3 ub512 | 2 | 44.2 | 54.1 | 54.1 | 13.79 |
| ctx51200 nc19 q4_0 offd0 ub512 | 5 | 48.5 | 33.7 | 33.7 | 13.73 |
| ctx51200 nc20 q8_0 offd0 ub512 | 5 | 45.9 | 34.2 | 34.2 | 13.62 |
| ctx51200 nc21 q4_0 draft-mtpd2 ub512 | 2 | 45.5 | 51.8 | 51.8 | 13.82 |
| ctx51200 nc21 q4_0 draft-mtpd3 ub512 | 2 | 42.0 | 55.4 | 55.4 | 13.82 |
| ctx51200 nc22 q8_0 draft-mtpd2 ub512 | 2 | 41.6 | 46.5 | 46.5 | 13.71 |
| ctx51200 nc22 q8_0 draft-mtpd3 ub512 | 2 | 42.1 | 53.5 | 53.5 | 13.71 |

## Verify CAND3/CAND4 @102K (N=3) (36 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| CAND3-n23ub1024bs | 18 | 402.9 | 53.8 | 51.8 | 13.71 |
| CAND4-n22ub512bs | 18 | 254.4 | 59.8 | 61.8 | 13.83 |

## Verify CAND1/CAND2 @102K (N=3) (54 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| BASE | 18 | 257.7 | 53.9 | 52.3 | 13.83 |
| CAND1-ub1024 | 18 | 418.6 | 51.5 | 52.8 | 14.17 |
| CAND2-ub1024-bs | 18 | 420.6 | 54.4 | 57.4 | 14.17 |

## Threads A/B @102K (36 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| CUR-t8tb8 | 18 | 253.7 | 60.4 | 61.4 | 13.83 |
| TEST-t8tb16 | 18 | 252.7 | 55.7 | 55.2 | 13.83 |

## A/B sweep @102K (30 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| A-d2 | 6 | 250.5 | 51.4 | 54.6 | 13.82 |
| B1-n23d3 | 6 | 243.4 | 52.8 | 53.8 | 13.37 |
| B2-n23d2 | 6 | 245.5 | 49.0 | 50.8 | 13.37 |
| BASE | 6 | 253.1 | 54.4 | 55.0 | 13.83 |
| C-n23d3ub1024 | 6 | 409.8 | 53.2 | 55.8 | 13.71 |

## Fast suite (21 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
|  | 21 | 143.2 | 48.5 | 48.5 | 15.31 |

## 32K gate (engine32) (111 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| BASE32 | 18 | 262.1 | 55.6 | 54.9 | 13.50 |
| BATCH-par16 | 3 | None | None | None | 14.29 |
| MOECACHE512 | 18 | 269.9 | 15.1 | 15.7 | 14.01 |
| NC17 | 18 | 282.3 | 48.3 | 48.7 | 14.36 |
| Q8BASE | 18 | 271.0 | 63.8 | 62.2 | 13.70 |
| Q8UB1024 | 18 | 450.6 | 57.0 | 58.5 | 13.88 |
| UB1024 | 18 | 452.0 | 56.8 | 55.6 | 13.68 |

## TITAN ENGINE Phase 1 draft-path @32K (72 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| Q8UB1024 | 18 | 448.5 | 54.7 | 53.9 | 13.94 |
| Q8UB1024-dub256 | 18 | 441.1 | 54.6 | 56.3 | 13.77 |
| Q8UB1024-poll100 | 18 | 448.2 | 53.5 | 56.3 | 13.94 |
| Q8UB1024-psplit25 | 18 | 450.2 | 55.0 | 53.6 | 13.94 |

## F16 KV + ub1024@256K (39 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| A1-f16-51k-n24 | 6 | 227.2 | 53.1 | 55.4 | 13.22 |
| A2-f16-51k-n26 | 6 | 214.3 | 51.2 | 52.5 | 12.31 |
| A3-f16-102k-n26 | 6 | 212.7 | 48.2 | 47.7 | 13.76 |
| A4-f16-102k-n28 | 6 | 173.9 | 47.9 | 48.1 | 12.85 |
| A5-Kf16Vq8-102k-n24 | 6 | 232.6 | 54.9 | 56.3 | 14.21 |
| B0-256k-ub512 | 4 | 204.7 | 30.6 | 30.7 | 12.14 |
| B1-256k-ub1024 | 5 | 352.9 | 31.1 | 31.6 | 12.73 |

## 256K MTP partial (mtp256) (2 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
|  | 2 | 156.7 | 26.3 | 26.3 | 13.75 |

## ncmoe ladder @32K q8_0 (40 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| Q8-NC17 | 2 | 88.7 | 32.7 | 32.8 | 14.39 |
| Q8-NC19 | 2 | 149.5 | 48.1 | 48.0 | 14.37 |
| Q8-NC23 | 18 | 246.9 | 56.4 | 55.2 | 12.79 |
| Q8-NC25 | 18 | 224.1 | 51.0 | 50.9 | 11.88 |

## Process tuning A/B @32K (8 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| CTL | 2 | 211.8 | 56.5 | 56.5 | 13.70 |
| PIN | 2 | 211.1 | 55.3 | 55.4 | 13.70 |
| PINPRIO | 2 | 212.4 | 54.4 | 54.4 | 13.70 |
| PINPRIOWS | 2 | 210.0 | 52.3 | 52.3 | 13.70 |

## 256K probes (phase2k) (27 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| P1-nc24-ub1024-off | 8 | 347.3 | 27.6 | 28.2 | 13.52 |
| P2-nc24-ub1024-d3 | 8 | 30.7 | 13.6 | 14.1 | 13.84 |
| P3-nc22-ub1024-d3 | 8 | 24.3 | 13.2 | 14.7 | 13.16 |
| P4-nc26-ub2048-off | 3 | 75.8 | 17.0 | 17.4 | 12.72 |

## IQ2_XS bench @102K (phase3k) (64 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| IQ2-NC13-1024 | 8 | 832.8 | 60.2 | 55.8 | 10.93 |
| IQ2-NC13-512 | 8 | 512.4 | 57.7 | 56.2 | 10.39 |
| IQ2-NC17-1024 | 8 | 727.9 | 55.3 | 53.5 | 10.02 |
| IQ2-NC17-512 | 8 | 432.9 | 51.4 | 52.9 | 9.48 |
| IQ2-NC21-512 | 8 | 374.3 | 45.0 | 45.4 | 8.58 |
| IQ2-NC5-1024 | 8 | 1190.5 | 76.2 | 73.8 | 12.74 |
| IQ2-NC9-1024 | 8 | 987.0 | 63.5 | 62.1 | 11.84 |
| IQ2-NC9-512 | 8 | 638.7 | 65.7 | 66.7 | 11.30 |

## IQ3_S bench @102K (phase3k, partial) (70 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| IQ3-NC13-1024 | 8 | 115.4 | 29.4 | 31.1 | 14.23 |
| IQ3-NC13-512 | 8 | 358.3 | 10.6 | 10.4 | 14.31 |
| IQ3-NC17-1024 | 8 | 592.8 | 45.7 | 47.0 | 14.05 |
| IQ3-NC17-512 | 8 | 338.4 | 44.6 | 47.3 | 13.55 |
| IQ3-NC21-512 | 8 | 299.2 | 40.3 | 41.9 | 12.14 |
| IQ3-NC3-1024 | 6 | 128.0 | 15.1 | 13.5 | 14.20 |
| IQ3-NC5-1024 | 8 | 129.4 | 10.5 | 11.7 | 14.01 |
| IQ3-NC9-1024 | 8 | 120.9 | 23.7 | 23.5 | 14.19 |
| IQ3-NC9-512 | 8 | 95.7 | 17.7 | 19.0 | 14.13 |

## Phase0 AD-IQ2 MMVQ/d1 A/B @102K (phase4q) (23 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| AD2-base-NC13-1024-d1 | 8 | 634.0 | 24.8 | 25.9 | 10.93 |
| AD2-base-NC13-1024-d3 | 8 | 641.0 | 28.1 | 27.2 | 10.93 |
| AD2-nommvq-NC13-1024-d3 | 7 | 619.8 | 24.6 | 17.5 | 10.90 |

## ISTA IQ2_S bench @102K (phase4q) (32 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| ISTA-NC13-1024 | 8 | 704.4 | 28.7 | 34.0 | 11.29 |
| ISTA-NC17-1024 | 8 | 532.8 | 22.9 | 16.0 | 10.30 |
| ISTA-NC5-1024 | 8 | 569.5 | 7.0 | 13.7 | 12.99 |
| ISTA-NC9-1024 | 8 | 800.8 | 34.1 | 23.1 | 12.13 |

## ISTA IQ2_S full bench @32K partial-stopped (phase4q) (42 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| ISTA32-NC0-1024 | 8 | 1558.8 | 108.5 | 103.1 | 12.81 |
| ISTA32-NC13-1024 | 8 | 562.4 | 7.1 | 9.8 | 10.16 |
| ISTA32-NC17-1024 | 2 | 347.8 | 9.3 | 10.1 | 9.23 |
| ISTA32-NC3-1024 | 8 | 1136.7 | 46.9 | 47.9 | 12.27 |
| ISTA32-NC5-1024 | 8 | 1083.4 | 73.4 | 61.3 | 11.86 |
| ISTA32-NC9-1024 | 8 | 727.0 | 3.1 | 9.6 | 11.03 |

## ISTA needle gate @102K NC9 (phase4q) (2 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| ISTA-NC9-1024-NEEDLE | 2 | 497.1 | 35.7 | 15.1 | 12.49 |

## ISTA needle gate @256K NC9 (phase4q) (2 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| ISTA-NC9-1024-NEEDLE256K | 2 | 216.8 | 13.4 | 22.1 | 14.18 |

## Server A/B shifts (abshift) (9 rows)

| config | n_ok | median pp | median tg | mean-tg | peakP GiB |
|---|---|---|---|---|---|
| pp256nc28-ctl | 3 | 416.2 | 26.3 | 26.3 | 11.16 |
| pp256nc28-par | 3 | 470.3 | 25.4 | 25.4 | 11.16 |
| pp256u512-par | 3 | 504.0 | 27.1 | 27.1 | 12.07 |

- **Total measured rows: 787**

## 3. Byte audit (why the numbers are what they are)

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


## 4. llama.cpp modifications (custom branch phase1a-perf, local only — never pushed)

Clone: `vendor/llama.cpp-src-b13016` at tag **b13016** (fac2b15), branch `phase1a-perf`. Production binary (`vendor/llama.cpp/b13016`) is untouched stock.

### Commits

```
10829f4 phase2k: pipeline gate env, sched copies override, copy counters
4d46cea phase1b: scheduler timers, static slot-pool moe-cache (measured -28%, rejected), routing profiler
86a74d2 phase1a/1b profiling + AVX512/VNNI kernel experiments (measured no-promote)
```

### Diff vs b13016 (working tree, incl. uncommitted)

```
ggml/src/ggml-backend.cpp           |  67 ++++++++
 ggml/src/ggml-cpu/arch/x86/quants.c | 333 +++++++++++++++++++++++++++++++++++-
 ggml/src/ggml-cpu/ggml-cpu.c        | 150 +++++++++++++++-
 src/llama-context.cpp               |   4 +-
 src/llama-moe-cache.cpp             | 104 ++++++++++-
 5 files changed, 651 insertions(+), 7 deletions(-)
```

### What each change is and its measured verdict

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

## 5. What we reached (chronology)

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


## Appendix — every measured row (full results, start to now)


### Main matrix (Dec 8-9, trend level) (67 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-09 17:38 | ctx102400 nc20 q4_0 offd0 ub512 | - | json | 43.02 | 33.37 | None | 13.673 | 15.118 | 2346.0 | 3 | True |
| 12-09 20:05 | ctx102400 nc20 q4_0 offd0 ub512 | - | json | 46.31 | 33.09 | None | 13.673 | 14.738 | 4097.4 | 3 | True |
| 12-09 17:39 | ctx102400 nc20 q4_0 offd0 ub512 | - | prose | 47.18 | 33.28 | None | 13.673 | 15.177 | 1342.0 | 3 | True |
| 12-09 20:06 | ctx102400 nc20 q4_0 offd0 ub512 | - | prose | 46.15 | 33.83 | None | 13.673 | 14.858 | 15523.3 | 3 | True |
| 12-09 04:01 | ctx102400 nc20 q4_0 offd0 ub512 | - | retrieval | 256.11 | 27.8 | None | 13.673 | 15.199 | 99457.0 | 3 | True |
| 12-09 17:28 | ctx102400 nc21 q8_0 offd0 ub512 | - | json | 42.67 | 32.41 | None | 13.916 | 15.181 | 2302.5 | 3 | True |
| 12-09 19:36 | ctx102400 nc21 q8_0 offd0 ub512 | - | json | 42.53 | 32.38 | None | 13.916 | 15.172 | 2869.8 | 3 | True |
| 12-09 17:29 | ctx102400 nc21 q8_0 offd0 ub512 | - | prose | 42.58 | 32.45 | None | 13.916 | 15.179 | 2579.1 | 3 | True |
| 12-09 19:37 | ctx102400 nc21 q8_0 offd0 ub512 | - | prose | 42.22 | 32.39 | None | 13.916 | 15.172 | 25415.2 | 3 | True |
| 12-09 03:53 | ctx102400 nc21 q8_0 offd0 ub512 | - | retrieval | 249.51 | 31.47 | None | 13.917 | 15.174 | 77579.3 | 3 | True |
| 12-09 20:15 | ctx102400 nc22 q4_0 draft-mtpd2 ub512 | - | json | 36.73 | 44.7 | 71.3 | 14.068 | 15.18 | 14339.7 | 3 | True |
| 12-09 20:16 | ctx102400 nc22 q4_0 draft-mtpd2 ub512 | - | prose | 42.55 | 44.2 | 71.4 | 14.068 | 15.308 | 65416.8 | 3 | True |
| 12-09 20:25 | ctx102400 nc22 q4_0 draft-mtpd3 ub512 | - | json | 39.74 | 61.14 | 67.1 | 14.068 | 15.127 | 13219.7 | 3 | True |
| 12-09 20:25 | ctx102400 nc22 q4_0 draft-mtpd3 ub512 | - | prose | 42.15 | 42.04 | 51.0 | 14.072 | 15.192 | 6598.3 | 0 | True |
| 12-09 19:46 | ctx102400 nc23 q8_0 draft-mtpd2 ub512 | - | json | 39.25 | 47.25 | 74.6 | 14.307 | 15.107 | 7158.2 | 3 | True |
| 12-09 19:46 | ctx102400 nc23 q8_0 draft-mtpd2 ub512 | - | prose | 36.89 | 42.34 | 61.2 | 14.308 | 15.166 | 4563.0 | 3 | True |
| 12-09 19:55 | ctx102400 nc23 q8_0 draft-mtpd3 ub512 | - | json | 36.57 | 49.25 | 69.4 | 14.309 | 15.083 | 24665.8 | 3 | True |
| 12-09 19:56 | ctx102400 nc23 q8_0 draft-mtpd3 ub512 | - | prose | 37.75 | 45.49 | 61.0 | 14.309 | 15.15 | 1919.8 | 3 | True |
| 12-09 07:37 | ctx1048576 nc41 q8_0 offd0 ub512 | - | retrieval | 0.0 | 0.0 | None | 14.45 | 15.363 | 155886.5 | 0 | False |
| 12-09 04:25 | ctx153600 nc21 q4_0 offd0 ub512 | - | retrieval | 247.47 | 27.85 | None | 13.618 | 15.298 | 80230.1 | 3 | True |
| 12-09 21:27 | ctx153600 nc22 q8_0 offd0 ub512 | - | json | 35.57 | 28.23 | None | 13.947 | 15.338 | 18068.1 | 3 | True |
| 12-09 21:28 | ctx153600 nc22 q8_0 offd0 ub512 | - | prose | 38.24 | 26.94 | None | 13.947 | 15.159 | 54638.5 | 3 | True |
| 12-09 04:13 | ctx153600 nc22 q8_0 offd0 ub512 | - | retrieval | 238.05 | 29.82 | None | 14.21 | 15.295 | 80300.6 | 3 | True |
| 12-09 18:13 | ctx204800 nc21 q4_0 offd0 ub512 | - | json | 38.24 | 31.08 | None | 14.042 | 14.889 | 2987.8 | 3 | True |
| 12-09 18:15 | ctx204800 nc21 q4_0 offd0 ub512 | - | prose | 40.04 | 30.79 | None | 14.042 | 14.908 | 4237.8 | 3 | True |
| 12-09 04:56 | ctx204800 nc21 q4_0 offd0 ub512 | - | retrieval | 238.91 | 27.25 | None | 14.042 | 15.252 | 139690.0 | 3 | True |
| 12-09 17:56 | ctx204800 nc24 q8_0 offd0 ub512 | - | json | 35.28 | 28.76 | None | 14.073 | 15.182 | 5080.8 | 3 | True |
| 12-09 17:58 | ctx204800 nc24 q8_0 offd0 ub512 | - | prose | 36.97 | 28.87 | None | 14.073 | 15.156 | 4260.2 | 3 | True |
| 12-09 04:41 | ctx204800 nc24 q8_0 offd0 ub512 | - | retrieval | 218.56 | 26.53 | None | 14.073 | 15.179 | 93074.1 | 3 | True |
| 12-09 05:37 | ctx256000 nc22 q4_0 offd0 ub512 | - | retrieval | 229.11 | 28.88 | None | 14.16 | 15.177 | 87463.4 | 3 | True |
| 12-09 05:18 | ctx256000 nc27 q8_0 offd0 ub512 | - | retrieval | 191.17 | 26.08 | None | 13.575 | 15.17 | 98518.7 | 3 | True |
| 12-09 07:54 | ctx32768 nc19 q4_0 offd0 ub512 | - | json | 47.69 | 34.53 | None | 13.582 | 15.163 | 3180.0 | 3 | True |
| 12-09 18:36 | ctx32768 nc19 q4_0 offd0 ub512 | - | json | 45.83 | 34.44 | None | 13.582 | 15.175 | 4100.8 | 0 | True |
| 12-09 07:55 | ctx32768 nc19 q4_0 offd0 ub512 | - | prose | 45.86 | 34.11 | None | 13.582 | 15.162 | 2460.5 | 3 | True |
| 12-09 18:37 | ctx32768 nc19 q4_0 offd0 ub512 | - | prose | 45.9 | 34.35 | None | 13.582 | 15.222 | 48298.3 | 3 | True |
| 12-09 03:34 | ctx32768 nc19 q4_0 offd0 ub512 | - | retrieval | 260.01 | 34.87 | None | 13.583 | 15.296 | 81542.1 | 3 | True |
| 12-09 07:48 | ctx32768 nc19 q8_0 offd0 ub512 | - | json | 49.66 | 34.48 | None | 13.805 | 15.174 | 15421.9 | 3 | True |
| 12-09 18:20 | ctx32768 nc19 q8_0 offd0 ub512 | - | json | 45.09 | 32.74 | None | 13.805 | 15.19 | 2640.0 | 3 | True |
| 12-09 07:49 | ctx32768 nc19 q8_0 offd0 ub512 | - | prose | 52.75 | 34.08 | None | 13.805 | 15.148 | 2433.4 | 3 | True |
| 12-09 18:21 | ctx32768 nc19 q8_0 offd0 ub512 | - | prose | 46.97 | 32.85 | None | 13.805 | 15.176 | 11105.0 | 3 | True |
| 12-09 03:30 | ctx32768 nc19 q8_0 offd0 ub512 | - | retrieval | 257.19 | 34.6 | None | 13.806 | 15.22 | 117472.3 | 3 | True |
| 12-09 18:42 | ctx32768 nc21 q4_0 draft-mtpd2 ub512 | - | json | 42.63 | 49.35 | 77.3 | 13.558 | 15.162 | 5529.1 | 3 | True |
| 12-09 18:42 | ctx32768 nc21 q4_0 draft-mtpd2 ub512 | - | prose | 42.54 | 44.38 | 55.7 | 13.56 | 15.181 | 7083.4 | 3 | True |
| 12-09 18:47 | ctx32768 nc21 q4_0 draft-mtpd3 ub512 | - | json | 41.66 | 46.08 | 55.3 | 13.56 | 15.175 | 3003.6 | 3 | True |
| 12-09 18:48 | ctx32768 nc21 q4_0 draft-mtpd3 ub512 | - | prose | 42.86 | 44.96 | 53.1 | 13.562 | 15.176 | 4458.8 | 3 | True |
| 12-09 18:25 | ctx32768 nc21 q8_0 draft-mtpd2 ub512 | - | json | 40.93 | 53.78 | 89.3 | 13.781 | 15.191 | 42460.8 | 3 | True |
| 12-09 18:26 | ctx32768 nc21 q8_0 draft-mtpd2 ub512 | - | prose | 42.04 | 44.82 | 61.6 | 13.783 | 15.188 | 2945.7 | 3 | True |
| 12-09 18:30 | ctx32768 nc21 q8_0 draft-mtpd3 ub512 | - | json | 43.21 | 61.01 | 86.0 | 13.783 | 15.187 | 3918.2 | 3 | True |
| 12-09 18:31 | ctx32768 nc21 q8_0 draft-mtpd3 ub512 | - | prose | 45.13 | 47.25 | 51.9 | 13.785 | 15.186 | 4103.4 | 3 | True |
| 12-09 17:18 | ctx51200 nc19 q4_0 offd0 ub512 | - | json | 51.55 | 33.15 | None | 13.727 | 15.217 | 28726.7 | 0 | True |
| 12-09 19:13 | ctx51200 nc19 q4_0 offd0 ub512 | - | json | 48.55 | 33.67 | None | 13.727 | 15.079 | 93499.3 | 3 | True |
| 12-09 17:19 | ctx51200 nc19 q4_0 offd0 ub512 | - | prose | 47.03 | 35.51 | None | 13.727 | 14.992 | 23253.3 | 0 | True |
| 12-09 19:14 | ctx51200 nc19 q4_0 offd0 ub512 | - | prose | 46.89 | 35.42 | None | 13.727 | 15.041 | 936.2 | 0 | True |
| 12-09 03:44 | ctx51200 nc19 q4_0 offd0 ub512 | - | retrieval | 269.95 | 31.9 | None | 13.728 | 15.17 | 76914.7 | 3 | True |
| 12-09 17:09 | ctx51200 nc20 q8_0 offd0 ub512 | - | json | 43.42 | 34.25 | None | 13.619 | 15.072 | 23343.0 | 0 | True |
| 12-09 18:54 | ctx51200 nc20 q8_0 offd0 ub512 | - | json | 48.32 | 34.44 | None | 13.619 | 15.093 | 6307.3 | 0 | True |
| 12-09 17:10 | ctx51200 nc20 q8_0 offd0 ub512 | - | prose | 45.57 | 33.19 | None | 13.619 | 14.781 | 88465.2 | 3 | True |
| 12-09 18:55 | ctx51200 nc20 q8_0 offd0 ub512 | - | prose | 45.9 | 34.62 | None | 13.619 | 15.137 | 4125.3 | 3 | True |
| 12-09 03:39 | ctx51200 nc20 q8_0 offd0 ub512 | - | retrieval | 264.0 | 32.85 | None | 13.62 | 15.295 | 98239.8 | 3 | True |
| 12-09 19:20 | ctx51200 nc21 q4_0 draft-mtpd2 ub512 | - | json | 44.06 | 51.5 | 83.3 | 13.818 | 15.16 | 4328.7 | 3 | True |
| 12-09 19:21 | ctx51200 nc21 q4_0 draft-mtpd2 ub512 | - | prose | 46.94 | 52.06 | 75.4 | 13.818 | 15.098 | 1037.7 | 0 | True |
| 12-09 19:26 | ctx51200 nc21 q4_0 draft-mtpd3 ub512 | - | json | 42.8 | 56.44 | 75.9 | 13.818 | 15.179 | 3533.4 | 3 | True |
| 12-09 19:26 | ctx51200 nc21 q4_0 draft-mtpd3 ub512 | - | prose | 41.21 | 54.28 | 70.8 | 13.82 | 15.12 | 924.7 | 0 | True |
| 12-09 19:00 | ctx51200 nc22 q8_0 draft-mtpd2 ub512 | - | json | 42.29 | 48.65 | 74.8 | 13.71 | 15.071 | 2948.2 | 0 | True |
| 12-09 19:01 | ctx51200 nc22 q8_0 draft-mtpd2 ub512 | - | prose | 40.82 | 44.34 | 57.5 | 13.71 | 15.165 | 2272.2 | 0 | True |
| 12-09 19:07 | ctx51200 nc22 q8_0 draft-mtpd3 ub512 | - | json | 41.92 | 52.72 | 68.7 | 13.712 | 15.052 | 5381.9 | 0 | True |
| 12-09 19:07 | ctx51200 nc22 q8_0 draft-mtpd3 ub512 | - | prose | 42.22 | 54.2 | 69.4 | 13.714 | 15.021 | 1011.5 | 0 | True |

### Verify CAND3/CAND4 @102K (N=3) (36 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-10 01:39 | CAND3-n23ub1024bs | 1 | json1 | 277.08 | 58.59 | 88.4 | 13.711 | 15.267 | 16449.4 | 3 | True |
| 12-10 01:39 | CAND3-n23ub1024bs | 1 | json2 | 386.96 | 57.71 | 79.8 | 13.711 | 15.28 | 16098.9 | 3 | True |
| 12-10 01:39 | CAND3-n23ub1024bs | 1 | prose1 | 368.56 | 48.5 | 68.2 | 13.711 | 14.891 | 5493.3 | 0 | True |
| 12-10 01:39 | CAND3-n23ub1024bs | 1 | prose2 | 399.03 | 36.9 | 48.4 | 13.711 | 14.72 | 5675.3 | 3 | True |
| 12-10 01:38 | CAND3-n23ub1024bs | 1 | retrieval1 | 232.51 | 43.7 | 70.0 | 13.709 | 15.213 | 53011.9 | 3 | True |
| 12-10 01:39 | CAND3-n23ub1024bs | 1 | retrieval2 | 391.85 | 40.07 | 66.1 | 13.709 | 15.298 | 19846.6 | 3 | True |
| 12-10 01:40 | CAND3-n23ub1024bs | 2 | json1 | 406.7 | 62.86 | 91.0 | 13.713 | 14.911 | 1139.2 | 3 | True |
| 12-10 01:40 | CAND3-n23ub1024bs | 2 | json2 | 407.23 | 59.47 | 86.2 | 13.713 | 14.929 | 1410.9 | 3 | True |
| 12-10 01:41 | CAND3-n23ub1024bs | 2 | prose1 | 397.59 | 35.78 | 42.2 | 13.713 | 14.999 | 5245.4 | 3 | True |
| 12-10 01:41 | CAND3-n23ub1024bs | 2 | prose2 | 407.18 | 37.36 | 45.5 | 13.713 | 15.06 | 6371.8 | 3 | True |
| 12-10 01:40 | CAND3-n23ub1024bs | 2 | retrieval1 | 391.01 | 48.23 | 66.1 | 13.711 | 14.985 | 8553.3 | 3 | True |
| 12-10 01:40 | CAND3-n23ub1024bs | 2 | retrieval2 | 480.44 | 56.37 | 77.2 | 13.711 | 14.933 | 12223.6 | 3 | True |
| 12-10 01:42 | CAND3-n23ub1024bs | 3 | json1 | 391.13 | 63.66 | 91.8 | 13.713 | 15.032 | 1985.6 | 3 | True |
| 12-10 01:42 | CAND3-n23ub1024bs | 3 | json2 | 409.45 | 62.99 | 88.1 | 13.713 | 15.047 | 1110.4 | 3 | True |
| 12-10 01:42 | CAND3-n23ub1024bs | 3 | prose1 | 416.5 | 42.87 | 53.4 | 13.713 | 15.079 | 3388.3 | 3 | True |
| 12-10 01:42 | CAND3-n23ub1024bs | 3 | prose2 | 417.49 | 51.24 | 66.4 | 13.713 | 15.09 | 2938.7 | 0 | True |
| 12-10 01:41 | CAND3-n23ub1024bs | 3 | retrieval1 | 480.71 | 58.38 | 77.2 | 13.713 | 15.081 | 11041.5 | 3 | True |
| 12-10 01:42 | CAND3-n23ub1024bs | 3 | retrieval2 | 464.67 | 57.83 | 77.2 | 13.713 | 15.081 | 6107.1 | 3 | True |
| 12-10 01:45 | CAND4-n22ub512bs | 1 | json1 | 235.37 | 68.63 | 94.9 | 13.828 | 15.098 | 17649.7 | 3 | True |
| 12-10 01:45 | CAND4-n22ub512bs | 1 | json2 | 259.61 | 69.85 | 97.7 | 13.828 | 15.03 | 2796.2 | 3 | True |
| 12-10 01:46 | CAND4-n22ub512bs | 1 | prose1 | 239.43 | 51.57 | 62.1 | 13.828 | 14.986 | 2236.5 | 0 | True |
| 12-10 01:46 | CAND4-n22ub512bs | 1 | prose2 | 251.83 | 57.42 | 72.6 | 13.828 | 14.916 | 626.8 | 0 | True |
| 12-10 01:45 | CAND4-n22ub512bs | 1 | retrieval1 | 179.51 | 52.33 | 78.6 | 13.826 | 15.2 | 43168.0 | 3 | True |
| 12-10 01:45 | CAND4-n22ub512bs | 1 | retrieval2 | 291.49 | 60.66 | 78.6 | 13.828 | 15.117 | 4066.1 | 3 | True |
| 12-10 01:47 | CAND4-n22ub512bs | 2 | json1 | 260.13 | 71.06 | 96.7 | 13.828 | 14.931 | 5061.6 | 3 | True |
| 12-10 01:47 | CAND4-n22ub512bs | 2 | json2 | 256.9 | 59.13 | 84.4 | 13.828 | 14.913 | 3163.9 | 3 | True |
| 12-10 01:48 | CAND4-n22ub512bs | 2 | prose1 | 254.51 | 54.42 | 69.9 | 13.828 | 14.531 | 2659.7 | 0 | True |
| 12-10 01:48 | CAND4-n22ub512bs | 2 | prose2 | 251.29 | 68.56 | 97.4 | 13.828 | 14.506 | 1524.3 | 1 | True |
| 12-10 01:46 | CAND4-n22ub512bs | 2 | retrieval1 | 299.33 | 60.66 | 78.6 | 13.828 | 14.916 | 256.0 | 3 | True |
| 12-10 01:47 | CAND4-n22ub512bs | 2 | retrieval2 | 300.07 | 60.43 | 78.6 | 13.828 | 14.935 | 3571.4 | 3 | True |
| 12-10 01:49 | CAND4-n22ub512bs | 3 | json1 | 251.28 | 57.66 | 79.4 | 13.828 | 14.677 | 5648.3 | 3 | True |
| 12-10 01:49 | CAND4-n22ub512bs | 3 | json2 | 245.07 | 70.41 | 94.9 | 13.828 | 14.684 | 23348.3 | 3 | True |
| 12-10 01:49 | CAND4-n22ub512bs | 3 | prose1 | 250.19 | 44.15 | 56.0 | 13.828 | 14.612 | 3152.9 | 3 | True |
| 12-10 01:50 | CAND4-n22ub512bs | 3 | prose2 | 254.27 | 58.83 | 75.7 | 13.828 | 14.648 | 2487.6 | 0 | True |
| 12-10 01:48 | CAND4-n22ub512bs | 3 | retrieval1 | 299.76 | 60.37 | 78.6 | 13.828 | 14.432 | 652.0 | 3 | True |
| 12-10 01:49 | CAND4-n22ub512bs | 3 | retrieval2 | 294.32 | 58.21 | 78.6 | 13.828 | 14.677 | 39545.9 | 3 | True |

### Verify CAND1/CAND2 @102K (N=3) (54 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-10 01:15 | BASE | 1 | json1 | 212.32 | 64.11 | 90.7 | 13.826 | 14.96 | 8965.2 | 3 | True |
| 12-10 01:15 | BASE | 1 | json2 | 255.38 | 52.05 | 64.6 | 13.826 | 14.907 | 1438.7 | 1 | True |
| 12-10 01:15 | BASE | 1 | prose1 | 257.0 | 42.83 | 49.0 | 13.826 | 14.962 | 4681.8 | 3 | True |
| 12-10 01:16 | BASE | 1 | prose2 | 259.11 | 39.11 | 40.4 | 13.826 | 14.973 | 3138.9 | 3 | True |
| 12-10 01:14 | BASE | 1 | retrieval1 | 186.46 | 53.92 | 78.6 | 13.826 | 15.196 | 43696.1 | 3 | True |
| 12-10 01:14 | BASE | 1 | retrieval2 | 286.22 | 57.05 | 78.6 | 13.826 | 14.875 | 5412.4 | 3 | True |
| 12-10 01:17 | BASE | 2 | json1 | 240.7 | 62.99 | 89.2 | 13.826 | 14.958 | 3949.2 | 3 | True |
| 12-10 01:17 | BASE | 2 | json2 | 255.09 | 54.47 | 70.8 | 13.826 | 14.983 | 3818.1 | 3 | True |
| 12-10 01:17 | BASE | 2 | prose1 | 257.51 | 53.08 | 67.2 | 13.826 | 14.938 | 971.5 | 1 | True |
| 12-10 01:17 | BASE | 2 | prose2 | 257.98 | 46.74 | 53.7 | 13.826 | 14.905 | 2166.1 | 3 | True |
| 12-10 01:16 | BASE | 2 | retrieval1 | 299.47 | 58.47 | 78.6 | 13.826 | 14.984 | 7276.3 | 3 | True |
| 12-10 01:16 | BASE | 2 | retrieval2 | 298.06 | 55.77 | 78.6 | 13.826 | 14.963 | 1619.3 | 3 | True |
| 12-10 01:19 | BASE | 3 | json1 | 258.22 | 53.89 | 72.4 | 13.826 | 14.925 | 2870.6 | 3 | True |
| 12-10 01:19 | BASE | 3 | json2 | 254.07 | 49.89 | 59.8 | 13.826 | 14.917 | 869.8 | 0 | True |
| 12-10 01:19 | BASE | 3 | prose1 | 256.57 | 36.0 | 37.9 | 13.826 | 14.902 | 1504.8 | 0 | True |
| 12-10 01:19 | BASE | 3 | prose2 | 258.4 | 51.23 | 62.4 | 13.826 | 14.054 | 2752.5 | 0 | True |
| 12-10 01:18 | BASE | 3 | retrieval1 | 300.5 | 58.8 | 78.6 | 13.826 | 14.796 | 1270.3 | 3 | True |
| 12-10 01:18 | BASE | 3 | retrieval2 | 300.17 | 58.23 | 78.6 | 13.826 | 14.905 | 2664.3 | 3 | True |
| 12-10 01:22 | CAND1-ub1024 | 1 | json1 | 387.35 | 51.27 | 68.7 | 14.168 | 15.095 | 62648.1 | 1 | True |
| 12-10 01:22 | CAND1-ub1024 | 1 | json2 | 409.81 | 64.15 | 91.2 | 14.168 | 14.928 | 14734.6 | 3 | True |
| 12-10 01:22 | CAND1-ub1024 | 1 | prose1 | 409.99 | 44.77 | 70.3 | 14.168 | 15.256 | 37180.3 | 0 | True |
| 12-10 01:22 | CAND1-ub1024 | 1 | prose2 | 383.41 | 61.97 | 89.5 | 14.168 | 15.052 | 5561.0 | 0 | True |
| 12-10 01:21 | CAND1-ub1024 | 1 | retrieval1 | 264.14 | 53.86 | 80.0 | 14.165 | 15.2 | 52648.2 | 3 | True |
| 12-10 01:22 | CAND1-ub1024 | 1 | retrieval2 | 482.31 | 55.36 | 71.7 | 14.165 | 15.149 | 4586.5 | 3 | True |
| 12-10 01:23 | CAND1-ub1024 | 2 | json1 | 382.92 | 57.52 | 88.7 | 14.168 | 15.102 | 5721.9 | 3 | True |
| 12-10 01:23 | CAND1-ub1024 | 2 | json2 | 427.31 | 53.06 | 67.6 | 14.168 | 15.118 | 3271.9 | 0 | True |
| 12-10 01:24 | CAND1-ub1024 | 2 | prose1 | 421.86 | 51.79 | 69.2 | 14.168 | 15.124 | 24490.0 | 0 | True |
| 12-10 01:24 | CAND1-ub1024 | 2 | prose2 | 392.28 | 51.06 | 66.2 | 14.168 | 15.094 | 16243.3 | 0 | True |
| 12-10 01:23 | CAND1-ub1024 | 2 | retrieval1 | 417.65 | 48.03 | 66.1 | 14.168 | 15.075 | 14681.7 | 3 | True |
| 12-10 01:23 | CAND1-ub1024 | 2 | retrieval2 | 495.37 | 49.01 | 65.1 | 14.168 | 15.049 | 4186.5 | 3 | True |
| 12-10 01:25 | CAND1-ub1024 | 3 | json1 | 436.78 | 50.26 | 65.3 | 14.168 | 14.484 | 1109.9 | 0 | True |
| 12-10 01:25 | CAND1-ub1024 | 3 | json2 | 419.6 | 64.92 | 89.8 | 14.168 | 14.481 | 3419.9 | 3 | True |
| 12-10 01:25 | CAND1-ub1024 | 3 | prose1 | 423.88 | 41.36 | 47.4 | 14.168 | 14.569 | 6533.2 | 3 | True |
| 12-10 01:25 | CAND1-ub1024 | 3 | prose2 | 413.8 | 48.63 | 59.4 | 14.168 | 14.6 | 1813.9 | 0 | True |
| 12-10 01:24 | CAND1-ub1024 | 3 | retrieval1 | 468.69 | 48.8 | 66.1 | 14.168 | 15.105 | 22298.4 | 3 | True |
| 12-10 01:24 | CAND1-ub1024 | 3 | retrieval2 | 491.71 | 52.71 | 67.7 | 14.168 | 14.357 | 11602.9 | 3 | True |
| 12-10 01:28 | CAND2-ub1024-bs | 1 | json1 | 383.7 | 65.47 | 88.4 | 14.169 | 15.226 | 10230.3 | 3 | True |
| 12-10 01:28 | CAND2-ub1024-bs | 1 | json2 | 440.97 | 69.67 | 93.6 | 14.169 | 15.219 | 2828.4 | 3 | True |
| 12-10 01:28 | CAND2-ub1024-bs | 1 | prose1 | 420.17 | 40.54 | 43.3 | 14.169 | 15.214 | 20913.9 | 3 | True |
| 12-10 01:28 | CAND2-ub1024-bs | 1 | prose2 | 412.28 | 55.0 | 68.5 | 14.169 | 15.165 | 16883.1 | 0 | True |
| 12-10 01:27 | CAND2-ub1024-bs | 1 | retrieval1 | 264.16 | 55.93 | 80.0 | 14.167 | 15.337 | 55965.3 | 3 | True |
| 12-10 01:28 | CAND2-ub1024-bs | 1 | retrieval2 | 500.86 | 57.4 | 71.7 | 14.167 | 15.213 | 7365.7 | 3 | True |
| 12-10 01:29 | CAND2-ub1024-bs | 2 | json1 | 414.34 | 68.18 | 96.4 | 14.169 | 14.954 | 4914.7 | 3 | True |
| 12-10 01:29 | CAND2-ub1024-bs | 2 | json2 | 421.08 | 52.05 | 66.1 | 14.169 | 14.685 | 12973.2 | 1 | True |
| 12-10 01:29 | CAND2-ub1024-bs | 2 | prose1 | 409.94 | 53.82 | 65.9 | 14.169 | 14.547 | 2124.5 | 0 | True |
| 12-10 01:30 | CAND2-ub1024-bs | 2 | prose2 | 427.12 | 53.0 | 63.9 | 14.169 | 14.556 | 1010.4 | 0 | True |
| 12-10 01:29 | CAND2-ub1024-bs | 2 | retrieval1 | 504.87 | 53.44 | 66.1 | 14.169 | 15.067 | 733.5 | 3 | True |
| 12-10 01:29 | CAND2-ub1024-bs | 2 | retrieval2 | 493.42 | 51.92 | 65.1 | 14.169 | 15.053 | 9574.2 | 3 | True |
| 12-10 01:30 | CAND2-ub1024-bs | 3 | json1 | 424.0 | 55.3 | 67.6 | 14.169 | 14.695 | 447.6 | 0 | True |
| 12-10 01:31 | CAND2-ub1024-bs | 3 | json2 | 418.51 | 68.83 | 91.5 | 14.169 | 14.721 | 6203.2 | 3 | True |
| 12-10 01:31 | CAND2-ub1024-bs | 3 | prose1 | 414.96 | 44.26 | 47.6 | 14.169 | 14.767 | 2376.3 | 3 | True |
| 12-10 01:31 | CAND2-ub1024-bs | 3 | prose2 | 413.03 | 52.44 | 62.1 | 14.169 | 14.784 | 565.7 | 0 | True |
| 12-10 01:30 | CAND2-ub1024-bs | 3 | retrieval1 | 498.22 | 53.6 | 66.1 | 14.169 | 14.597 | 4929.3 | 3 | True |
| 12-10 01:30 | CAND2-ub1024-bs | 3 | retrieval2 | 494.38 | 55.61 | 67.7 | 14.169 | 14.692 | 5716.5 | 3 | True |

### Threads A/B @102K (36 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-10 02:03 | CUR-t8tb8 | 1 | json1 | 233.83 | 67.86 | 96.4 | 13.828 | 15.099 | 8713.0 | 3 | True |
| 12-10 02:03 | CUR-t8tb8 | 1 | json2 | 243.69 | 68.42 | 92.7 | 13.828 | 15.042 | 1275.0 | 3 | True |
| 12-10 02:03 | CUR-t8tb8 | 1 | prose1 | 248.09 | 67.97 | 95.8 | 13.828 | 14.989 | 4380.7 | 1 | True |
| 12-10 02:03 | CUR-t8tb8 | 1 | prose2 | 253.93 | 67.12 | 93.0 | 13.828 | 14.93 | 2004.3 | 2 | True |
| 12-10 02:02 | CUR-t8tb8 | 1 | retrieval1 | 184.93 | 55.02 | 78.6 | 13.825 | 15.206 | 47040.3 | 3 | True |
| 12-10 02:02 | CUR-t8tb8 | 1 | retrieval2 | 289.07 | 59.77 | 78.6 | 13.828 | 15.173 | 5251.2 | 3 | True |
| 12-10 02:04 | CUR-t8tb8 | 2 | json1 | 257.02 | 66.01 | 89.2 | 13.828 | 14.573 | 2398.7 | 3 | True |
| 12-10 02:05 | CUR-t8tb8 | 2 | json2 | 234.42 | 67.51 | 93.6 | 13.828 | 14.754 | 14427.9 | 3 | True |
| 12-10 02:05 | CUR-t8tb8 | 2 | prose1 | 250.37 | 53.87 | 65.7 | 13.828 | 14.769 | 971.8 | 1 | True |
| 12-10 02:05 | CUR-t8tb8 | 2 | prose2 | 253.52 | 53.56 | 64.5 | 13.828 | 14.758 | 1027.1 | 0 | True |
| 12-10 02:04 | CUR-t8tb8 | 2 | retrieval1 | 299.98 | 59.98 | 78.6 | 13.828 | 14.872 | 4897.8 | 3 | True |
| 12-10 02:04 | CUR-t8tb8 | 2 | retrieval2 | 299.22 | 59.32 | 78.6 | 13.828 | 14.898 | 324.9 | 3 | True |
| 12-10 02:06 | CUR-t8tb8 | 3 | json1 | 255.04 | 64.97 | 87.0 | 13.828 | 14.77 | 1170.9 | 3 | True |
| 12-10 02:06 | CUR-t8tb8 | 3 | json2 | 253.88 | 69.06 | 93.0 | 13.828 | 14.778 | 631.1 | 3 | True |
| 12-10 02:07 | CUR-t8tb8 | 3 | prose1 | 250.57 | 58.96 | 76.3 | 13.828 | 14.828 | 868.1 | 1 | True |
| 12-10 02:07 | CUR-t8tb8 | 3 | prose2 | 251.46 | 50.96 | 60.1 | 13.828 | 14.832 | 726.8 | 0 | True |
| 12-10 02:05 | CUR-t8tb8 | 3 | retrieval1 | 298.88 | 60.16 | 78.6 | 13.828 | 14.79 | 2943.4 | 3 | True |
| 12-10 02:06 | CUR-t8tb8 | 3 | retrieval2 | 299.83 | 60.59 | 78.6 | 13.828 | 14.789 | 3507.4 | 3 | True |
| 12-10 02:10 | TEST-t8tb16 | 1 | json1 | 209.92 | 63.82 | 97.7 | 13.828 | 14.72 | 7255.6 | 3 | True |
| 12-10 02:10 | TEST-t8tb16 | 1 | json2 | 252.5 | 62.68 | 89.8 | 13.828 | 14.776 | 9206.6 | 3 | True |
| 12-10 02:10 | TEST-t8tb16 | 1 | prose1 | 245.53 | 47.56 | 60.5 | 13.828 | 14.818 | 5233.2 | 3 | True |
| 12-10 02:10 | TEST-t8tb16 | 1 | prose2 | 249.85 | 68.28 | 98.7 | 13.828 | 14.837 | 2038.5 | 0 | True |
| 12-10 02:09 | TEST-t8tb16 | 1 | retrieval1 | 188.26 | 54.76 | 78.6 | 13.826 | 15.201 | 56690.8 | 3 | True |
| 12-10 02:10 | TEST-t8tb16 | 1 | retrieval2 | 286.0 | 57.67 | 78.6 | 13.828 | 15.035 | 4159.2 | 3 | True |
| 12-10 02:12 | TEST-t8tb16 | 2 | json1 | 240.27 | 63.9 | 90.7 | 13.828 | 14.878 | 7967.5 | 3 | True |
| 12-10 02:12 | TEST-t8tb16 | 2 | json2 | 253.37 | 47.97 | 59.2 | 13.828 | 14.854 | 844.4 | 0 | True |
| 12-10 02:12 | TEST-t8tb16 | 2 | prose1 | 250.05 | 51.83 | 66.2 | 13.828 | 14.853 | 586.7 | 0 | True |
| 12-10 02:12 | TEST-t8tb16 | 2 | prose2 | 255.25 | 41.04 | 44.5 | 13.828 | 14.903 | 2170.8 | 0 | True |
| 12-10 02:11 | TEST-t8tb16 | 2 | retrieval1 | 290.59 | 55.39 | 78.6 | 13.828 | 14.927 | 9439.7 | 3 | True |
| 12-10 02:11 | TEST-t8tb16 | 2 | retrieval2 | 288.02 | 55.98 | 78.6 | 13.828 | 14.883 | 16538.9 | 3 | True |
| 12-10 02:14 | TEST-t8tb16 | 3 | json1 | 256.99 | 47.7 | 59.7 | 13.828 | 14.819 | 2134.2 | 3 | True |
| 12-10 02:14 | TEST-t8tb16 | 3 | json2 | 252.98 | 62.23 | 87.3 | 13.828 | 14.828 | 1027.7 | 3 | True |
| 12-10 02:14 | TEST-t8tb16 | 3 | prose1 | 248.9 | 51.66 | 66.4 | 13.828 | 14.847 | 2408.7 | 0 | True |
| 12-10 02:14 | TEST-t8tb16 | 3 | prose2 | 250.35 | 38.75 | 40.4 | 13.828 | 14.736 | 4346.9 | 3 | True |
| 12-10 02:13 | TEST-t8tb16 | 3 | retrieval1 | 299.54 | 57.6 | 78.6 | 13.828 | 14.89 | 8317.4 | 3 | True |
| 12-10 02:13 | TEST-t8tb16 | 3 | retrieval2 | 299.54 | 57.19 | 78.6 | 13.828 | 14.791 | 630.8 | 3 | True |

### A/B sweep @102K (30 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-10 00:56 | A-d2 | - | json1 | 223.21 | 50.65 | 78.4 | 13.824 | 15.066 | 8887.2 | 3 | True |
| 12-10 00:56 | A-d2 | - | json2 | 257.35 | 59.55 | 96.3 | 13.824 | 15.017 | 6581.2 | 3 | True |
| 12-10 00:56 | A-d2 | - | prose1 | 256.39 | 52.22 | 82.7 | 13.824 | 15.001 | 80569.1 | 3 | True |
| 12-10 00:56 | A-d2 | - | prose2 | 244.54 | 60.38 | 99.3 | 13.824 | 14.966 | 10775.9 | 0 | True |
| 12-10 00:55 | A-d2 | - | retrieval1 | 187.41 | 48.38 | 77.6 | 13.824 | 15.17 | 47674.3 | 3 | True |
| 12-10 00:55 | A-d2 | - | retrieval2 | 289.56 | 50.53 | 76.0 | 13.824 | 15.162 | 89419.0 | 3 | True |
| 12-10 00:59 | B1-n23d3 | - | json1 | 212.26 | 64.8 | 92.7 | 13.369 | 14.48 | 11821.7 | 3 | True |
| 12-10 01:00 | B1-n23d3 | - | json2 | 249.51 | 47.47 | 57.5 | 13.369 | 14.528 | 11396.6 | 0 | True |
| 12-10 01:00 | B1-n23d3 | - | prose1 | 243.62 | 47.94 | 61.3 | 13.369 | 14.611 | 4296.8 | 3 | True |
| 12-10 01:00 | B1-n23d3 | - | prose2 | 243.09 | 51.93 | 66.8 | 13.369 | 14.62 | 1944.2 | 0 | True |
| 12-10 00:59 | B1-n23d3 | - | retrieval1 | 174.37 | 53.63 | 78.6 | 13.369 | 15.287 | 43209.7 | 3 | True |
| 12-10 00:59 | B1-n23d3 | - | retrieval2 | 282.29 | 56.93 | 78.6 | 13.369 | 15.032 | 19338.0 | 3 | True |
| 12-10 01:03 | B2-n23d2 | - | json1 | 210.19 | 47.82 | 79.8 | 13.368 | 15.04 | 17282.4 | 3 | True |
| 12-10 01:03 | B2-n23d2 | - | json2 | 246.1 | 48.65 | 70.6 | 13.368 | 14.977 | 5516.1 | 0 | True |
| 12-10 01:04 | B2-n23d2 | - | prose1 | 244.97 | 56.17 | 90.1 | 13.368 | 14.938 | 1362.8 | 3 | True |
| 12-10 01:04 | B2-n23d2 | - | prose2 | 250.09 | 52.18 | 79.2 | 13.368 | 14.877 | 1079.2 | 0 | True |
| 12-10 01:02 | B2-n23d2 | - | retrieval1 | 176.37 | 47.04 | 77.6 | 13.368 | 15.182 | 41952.6 | 3 | True |
| 12-10 01:03 | B2-n23d2 | - | retrieval2 | 281.89 | 49.26 | 77.6 | 13.368 | 15.146 | 17212.6 | 3 | True |
| 12-10 00:52 | BASE | - | json1 | 208.77 | 51.22 | 69.3 | 13.826 | 15.098 | 13005.6 | 3 | True |
| 12-10 00:52 | BASE | - | json2 | 251.49 | 63.69 | 91.2 | 13.826 | 15.115 | 33049.3 | 3 | True |
| 12-10 00:52 | BASE | - | prose1 | 254.65 | 48.1 | 58.4 | 13.826 | 15.029 | 6698.7 | 0 | True |
| 12-10 00:53 | BASE | - | prose2 | 256.72 | 54.9 | 70.6 | 13.826 | 15.026 | 820.8 | 1 | True |
| 12-10 00:51 | BASE | - | retrieval1 | 183.13 | 53.99 | 78.6 | 13.826 | 15.183 | 45356.2 | 3 | True |
| 12-10 00:52 | BASE | - | retrieval2 | 292.11 | 56.97 | 78.6 | 13.826 | 15.073 | 4456.2 | 3 | True |
| 12-10 01:06 | C-n23d3ub1024 | - | json1 | 349.63 | 55.76 | 77.9 | 13.708 | 15.115 | 9652.2 | 3 | True |
| 12-10 01:06 | C-n23d3ub1024 | - | json2 | 412.21 | 66.6 | 96.1 | 13.708 | 15.108 | 1839.3 | 3 | True |
| 12-10 01:07 | C-n23d3ub1024 | - | prose1 | 407.48 | 53.71 | 71.4 | 13.708 | 15.094 | 9067.7 | 0 | True |
| 12-10 01:07 | C-n23d3ub1024 | - | prose2 | 418.35 | 52.79 | 69.0 | 13.708 | 15.072 | 1747.4 | 0 | True |
| 12-10 01:06 | C-n23d3ub1024 | - | retrieval1 | 247.75 | 48.39 | 70.0 | 13.708 | 15.195 | 50643.6 | 3 | True |
| 12-10 01:06 | C-n23d3ub1024 | - | retrieval2 | 489.51 | 49.93 | 66.1 | 13.708 | 15.115 | 10869.1 | 3 | True |

### Fast suite (21 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-09 22:07 |  | - | json | 54.29 | 51.3 | 76.7 | 14.52 | 15.304 | 137330.7 | 3 | True |
| 12-09 22:09 |  | - | json | 52.95 | 50.1 | 97.3 | 14.52 | 15.199 | 72291.2 | 0 | True |
| 12-09 22:11 |  | - | json | 52.85 | 40.86 | 88.8 | 14.514 | 15.198 | 81616.7 | 0 | True |
| 12-09 22:12 |  | - | json | 52.82 | 50.02 | 74.3 | 15.19 | 15.217 | 89596.7 | 0 | True |
| 12-09 22:14 |  | - | json | 49.06 | 45.45 | 99.2 | 15.308 | 15.215 | 97539.1 | 0 | True |
| 12-09 22:16 |  | - | json | 51.69 | 52.34 | 95.5 | 15.193 | 15.195 | 63190.0 | 3 | True |
| 12-09 22:27 |  | - | json | 154.85 | 23.29 | None | 14.225 | 15.313 | 77166.5 | 1 | True |
| 12-09 22:07 |  | - | prose | 238.38 | 49.6 | 67.8 | 14.52 | 15.222 | 29631.3 | 0 | True |
| 12-09 22:09 |  | - | prose | 235.75 | 50.76 | 98.4 | 14.52 | 15.146 | 13044.4 | 0 | True |
| 12-09 22:11 |  | - | prose | 240.58 | 51.67 | 95.8 | 14.514 | 15.068 | 31661.8 | 0 | True |
| 12-09 22:13 |  | - | prose | 215.36 | 48.36 | 66.1 | 15.082 | 15.204 | 32118.3 | 1 | True |
| 12-09 22:15 |  | - | prose | 225.31 | 48.45 | 98.0 | 15.154 | 15.08 | 5086.2 | 1 | True |
| 12-09 22:17 |  | - | prose | 227.7 | 50.74 | 97.2 | 15.145 | 15.124 | 5508.1 | 0 | True |
| 12-09 21:59 |  | - | retrieval | 143.21 | 31.39 | None | 13.531 | 15.205 | 68359.8 | 3 | True |
| 12-09 22:00 |  | - | retrieval | 136.13 | 58.34 | 92.0 | 14.376 | 15.265 | 73856.2 | 3 | True |
| 12-09 22:02 |  | - | retrieval | 139.04 | 32.47 | None | 14.203 | 15.216 | 100863.0 | 3 | True |
| 12-09 22:02 |  | - | retrieval | 139.04 | 32.47 | None | 14.203 | 15.216 | 100863.0 | 3 | True |
| 12-09 22:03 |  | - | retrieval | 289.22 | 33.23 | None | 14.022 | 15.125 | 7804.2 | 3 | True |
| 12-09 22:04 |  | - | retrieval | 267.94 | 33.91 | None | 14.105 | 15.115 | 24594.6 | 3 | True |
| 12-09 22:05 |  | - | retrieval | 137.66 | 51.32 | 78.6 | 14.872 | 15.268 | 77965.5 | 3 | True |
| 12-09 22:26 |  | - | retrieval | 224.85 | 22.18 | None | 14.557 | 15.379 | 93480.3 | 3 | True |

### 32K gate (engine32) (111 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-10 17:59 | BASE32 | 1 | json1 | 245.44 | 56.89 | 69.2 | 13.501 | 15.144 | 6724.7 | 0 | True |
| 12-10 17:59 | BASE32 | 1 | json2 | 257.56 | 52.12 | 60.3 | 13.501 | 15.138 | 20535.3 | 0 | True |
| 12-10 18:00 | BASE32 | 1 | prose1 | 255.95 | 51.67 | 60.0 | 13.501 | 15.095 | 23536.8 | 0 | True |
| 12-10 18:00 | BASE32 | 1 | prose2 | 262.63 | 56.48 | 68.7 | 13.501 | 15.011 | 1600.5 | 0 | True |
| 12-10 17:58 | BASE32 | 1 | retrieval1 | 198.82 | 52.81 | 70.0 | 13.499 | 15.309 | 45348.9 | 3 | True |
| 12-10 17:59 | BASE32 | 1 | retrieval2 | 297.33 | 57.66 | 72.9 | 13.499 | 15.25 | 7216.2 | 3 | True |
| 12-10 18:01 | BASE32 | 2 | json1 | 261.91 | 56.4 | 67.9 | 13.501 | 14.738 | 1295.8 | 0 | True |
| 12-10 18:01 | BASE32 | 2 | json2 | 262.39 | 53.82 | 63.7 | 13.501 | 14.757 | 1404.4 | 0 | True |
| 12-10 18:01 | BASE32 | 2 | prose1 | 260.54 | 50.63 | 57.5 | 13.501 | 14.778 | 1231.4 | 0 | True |
| 12-10 18:02 | BASE32 | 2 | prose2 | 258.84 | 51.34 | 60.8 | 13.501 | 15.058 | 10551.0 | 0 | True |
| 12-10 18:00 | BASE32 | 2 | retrieval1 | 290.21 | 57.3 | 70.0 | 13.501 | 15.179 | 25108.6 | 3 | True |
| 12-10 18:01 | BASE32 | 2 | retrieval2 | 300.61 | 52.08 | 60.6 | 13.501 | 14.722 | 4807.2 | 3 | True |
| 12-10 18:03 | BASE32 | 3 | json1 | 264.65 | 57.15 | 69.2 | 13.501 | 14.95 | 535.8 | 0 | True |
| 12-10 18:03 | BASE32 | 3 | json2 | 264.98 | 55.71 | 68.2 | 13.501 | 14.978 | 2669.8 | 0 | True |
| 12-10 18:03 | BASE32 | 3 | prose1 | 254.78 | 45.46 | 51.0 | 13.501 | 14.927 | 7890.4 | 0 | True |
| 12-10 18:03 | BASE32 | 3 | prose2 | 261.76 | 55.58 | 67.5 | 13.501 | 14.911 | 1586.6 | 0 | True |
| 12-10 18:02 | BASE32 | 3 | retrieval1 | 300.76 | 60.75 | 75.4 | 13.501 | 14.968 | 513.9 | 3 | True |
| 12-10 18:03 | BASE32 | 3 | retrieval2 | 301.01 | 57.97 | 70.0 | 13.501 | 14.912 | 454.8 | 3 | True |
| 12-10 18:44 | BATCH-par16 | - | batch | None | None | None | None | None | None | None | True |
| 12-10 18:44 | BATCH-par16 | - | batch16 | None | None | None | 14.292 | 15.323 | None | None | True |
| 12-10 18:41 | BATCH-par16 | - | batch8 | None | None | None | 14.29 | 15.323 | None | None | True |
| 12-10 18:13 | MOECACHE512 | 1 | json1 | 246.2 | 14.8 | 65.7 | 14.008 | 15.176 | 6683.3 | 0 | True |
| 12-10 18:13 | MOECACHE512 | 1 | json2 | 258.61 | 15.09 | 66.4 | 14.008 | 14.959 | 813.7 | 0 | True |
| 12-10 18:14 | MOECACHE512 | 1 | prose1 | 255.79 | 15.15 | 68.7 | 14.008 | 14.706 | 4216.9 | 0 | True |
| 12-10 18:14 | MOECACHE512 | 1 | prose2 | 260.24 | 14.23 | 62.4 | 14.008 | 14.862 | 6682.4 | 0 | True |
| 12-10 18:12 | MOECACHE512 | 1 | retrieval1 | 193.14 | 17.0 | 72.9 | 14.005 | 15.312 | 43326.3 | 3 | True |
| 12-10 18:12 | MOECACHE512 | 1 | retrieval2 | 306.43 | 20.24 | 90.2 | 14.007 | 15.079 | 3596.6 | 3 | True |
| 12-10 18:16 | MOECACHE512 | 2 | json1 | 273.27 | 15.27 | 67.4 | 14.008 | 14.916 | 380.7 | 0 | True |
| 12-10 18:16 | MOECACHE512 | 2 | json2 | 271.24 | 15.71 | 69.5 | 14.008 | 14.914 | 515.5 | 0 | True |
| 12-10 18:17 | MOECACHE512 | 2 | prose1 | 269.54 | 13.77 | 58.2 | 14.008 | 14.932 | 2819.7 | 0 | True |
| 12-10 18:18 | MOECACHE512 | 2 | prose2 | 263.85 | 14.49 | 63.1 | 14.008 | 14.982 | 772.6 | 0 | True |
| 12-10 18:15 | MOECACHE512 | 2 | retrieval1 | 311.88 | 15.78 | 63.1 | 14.008 | 14.927 | 1749.6 | 3 | True |
| 12-10 18:15 | MOECACHE512 | 2 | retrieval2 | 315.76 | 19.65 | 90.2 | 14.008 | 14.929 | 2971.7 | 3 | True |
| 12-10 18:19 | MOECACHE512 | 3 | json1 | 270.87 | 14.95 | 66.4 | 14.008 | 14.568 | 5001.9 | 0 | True |
| 12-10 18:20 | MOECACHE512 | 3 | json2 | 270.22 | 14.42 | 59.3 | 14.008 | 14.571 | 3002.5 | 0 | True |
| 12-10 18:20 | MOECACHE512 | 3 | prose1 | 267.2 | 14.5 | 59.0 | 14.008 | 14.573 | 468.3 | 0 | True |
| 12-10 18:21 | MOECACHE512 | 3 | prose2 | 268.55 | 14.71 | 64.6 | 14.008 | 14.566 | 857.2 | 0 | True |
| 12-10 18:18 | MOECACHE512 | 3 | retrieval1 | 314.62 | 18.67 | 90.2 | 14.008 | 14.683 | 185.4 | 3 | True |
| 12-10 18:18 | MOECACHE512 | 3 | retrieval2 | 317.33 | 19.68 | 90.2 | 14.008 | 14.53 | 316.2 | 3 | True |
| 12-10 18:24 | NC17 | 1 | json1 | 260.97 | 50.15 | 69.5 | 14.355 | 15.133 | 8527.5 | 0 | True |
| 12-10 18:24 | NC17 | 1 | json2 | 282.01 | 45.24 | 59.8 | 14.355 | 15.119 | 4307.2 | 0 | True |
| 12-10 18:24 | NC17 | 1 | prose1 | 277.0 | 46.02 | 61.4 | 14.357 | 15.078 | 1826.3 | 0 | True |
| 12-10 18:24 | NC17 | 1 | prose2 | 279.43 | 48.56 | 66.1 | 14.357 | 15.068 | 795.4 | 0 | True |
| 12-10 18:23 | NC17 | 1 | retrieval1 | 216.8 | 51.79 | 75.4 | 14.355 | 15.313 | 44227.1 | 3 | True |
| 12-10 18:23 | NC17 | 1 | retrieval2 | 320.45 | 54.53 | 77.2 | 14.355 | 15.233 | 745.1 | 3 | True |
| 12-10 18:26 | NC17 | 2 | json1 | 282.62 | 50.79 | 70.3 | 14.357 | 15.025 | 604.2 | 0 | True |
| 12-10 18:26 | NC17 | 2 | json2 | 283.13 | 47.15 | 63.7 | 14.357 | 14.983 | 490.6 | 0 | True |
| 12-10 18:26 | NC17 | 2 | prose1 | 279.0 | 48.01 | 65.4 | 14.357 | 14.997 | 1332.8 | 0 | True |
| 12-10 18:26 | NC17 | 2 | prose2 | 279.16 | 48.11 | 64.9 | 14.357 | 15.012 | 477.5 | 0 | True |
| 12-10 18:25 | NC17 | 2 | retrieval1 | 320.9 | 49.89 | 70.0 | 14.357 | 15.053 | 207.8 | 3 | True |
| 12-10 18:25 | NC17 | 2 | retrieval2 | 320.82 | 50.3 | 70.0 | 14.357 | 15.023 | 1812.0 | 3 | True |
| 12-10 18:27 | NC17 | 3 | json1 | 284.44 | 44.25 | 57.4 | 14.357 | 14.966 | 1256.3 | 0 | True |
| 12-10 18:28 | NC17 | 3 | json2 | 282.68 | 46.58 | 63.0 | 14.357 | 14.95 | 1173.2 | 0 | True |
| 12-10 18:28 | NC17 | 3 | prose1 | 278.97 | 50.04 | 68.5 | 14.357 | 14.809 | 522.6 | 0 | True |
| 12-10 18:28 | NC17 | 3 | prose2 | 279.42 | 48.75 | 66.4 | 14.357 | 14.821 | 628.4 | 0 | True |
| 12-10 18:27 | NC17 | 3 | retrieval1 | 318.71 | 47.44 | 64.1 | 14.357 | 15.074 | 6108.3 | 3 | True |
| 12-10 18:27 | NC17 | 3 | retrieval2 | 321.01 | 47.85 | 64.1 | 14.357 | 14.931 | 714.0 | 3 | True |
| 12-10 18:31 | Q8BASE | 1 | json1 | 245.24 | 66.55 | 87.3 | 13.704 | 15.188 | 8348.6 | 3 | True |
| 12-10 18:31 | Q8BASE | 1 | json2 | 268.62 | 69.96 | 89.8 | 13.704 | 15.073 | 632.8 | 3 | True |
| 12-10 18:31 | Q8BASE | 1 | prose1 | 267.82 | 55.68 | 65.7 | 13.704 | 14.987 | 2238.7 | 0 | True |
| 12-10 18:32 | Q8BASE | 1 | prose2 | 263.65 | 54.15 | 63.0 | 13.704 | 14.94 | 11882.6 | 0 | True |
| 12-10 18:30 | Q8BASE | 1 | retrieval1 | 203.23 | 62.73 | 84.9 | 13.702 | 15.304 | 45407.9 | 3 | True |
| 12-10 18:31 | Q8BASE | 1 | retrieval2 | 299.4 | 66.41 | 84.9 | 13.704 | 15.183 | 5147.6 | 3 | True |
| 12-10 18:33 | Q8BASE | 2 | json1 | 272.77 | 70.63 | 93.3 | 13.704 | 14.927 | 978.9 | 3 | True |
| 12-10 18:33 | Q8BASE | 2 | json2 | 274.24 | 68.28 | 87.8 | 13.704 | 14.93 | 1048.8 | 3 | True |
| 12-10 18:33 | Q8BASE | 2 | prose1 | 270.78 | 54.34 | 63.2 | 13.704 | 14.662 | 613.9 | 0 | True |
| 12-10 18:33 | Q8BASE | 2 | prose2 | 269.99 | 51.8 | 58.5 | 13.704 | 14.675 | 1243.2 | 0 | True |
| 12-10 18:32 | Q8BASE | 2 | retrieval1 | 311.19 | 64.89 | 84.9 | 13.704 | 14.923 | 142.5 | 3 | True |
| 12-10 18:33 | Q8BASE | 2 | retrieval2 | 308.55 | 66.1 | 84.9 | 13.704 | 14.903 | 246.7 | 3 | True |
| 12-10 18:35 | Q8BASE | 3 | json1 | 271.16 | 57.42 | 69.2 | 13.704 | 14.854 | 6757.6 | 0 | True |
| 12-10 18:35 | Q8BASE | 3 | json2 | 273.87 | 53.26 | 61.8 | 13.704 | 14.868 | 1902.1 | 0 | True |
| 12-10 18:35 | Q8BASE | 3 | prose1 | 270.18 | 55.63 | 65.7 | 13.704 | 14.859 | 553.5 | 0 | True |
| 12-10 18:35 | Q8BASE | 3 | prose2 | 270.01 | 57.3 | 68.4 | 13.704 | 14.829 | 915.3 | 0 | True |
| 12-10 18:34 | Q8BASE | 3 | retrieval1 | 312.15 | 66.83 | 84.9 | 13.704 | 14.658 | 202.8 | 3 | True |
| 12-10 18:34 | Q8BASE | 3 | retrieval2 | 312.15 | 66.6 | 84.9 | 13.704 | 14.627 | 451.2 | 3 | True |
| 12-10 18:47 | Q8UB1024 | 1 | json1 | 401.57 | 49.37 | 57.8 | 13.877 | 15.144 | 15247.4 | 0 | True |
| 12-10 18:47 | Q8UB1024 | 1 | json2 | 446.21 | 70.66 | 96.4 | 13.877 | 14.984 | 1767.7 | 0 | True |
| 12-10 18:47 | Q8UB1024 | 1 | prose1 | 441.13 | 55.55 | 66.4 | 13.877 | 15.025 | 1710.4 | 0 | True |
| 12-10 18:47 | Q8UB1024 | 1 | prose2 | 445.24 | 54.14 | 63.9 | 13.877 | 15.015 | 1385.2 | 0 | True |
| 12-10 18:46 | Q8UB1024 | 1 | retrieval1 | 278.17 | 51.32 | 68.9 | 13.877 | 15.331 | 45463.3 | 3 | True |
| 12-10 18:46 | Q8UB1024 | 1 | retrieval2 | 524.65 | 57.41 | 68.9 | 13.877 | 15.247 | 5455.3 | 3 | True |
| 12-10 18:48 | Q8UB1024 | 2 | json1 | 454.67 | 51.63 | 58.5 | 13.878 | 15.03 | 1344.3 | 0 | True |
| 12-10 18:48 | Q8UB1024 | 2 | json2 | 453.12 | 72.13 | 95.8 | 13.878 | 14.902 | 2227.8 | 3 | True |
| 12-10 18:48 | Q8UB1024 | 2 | prose1 | 446.64 | 52.21 | 59.4 | 13.878 | 14.715 | 527.5 | 0 | True |
| 12-10 18:48 | Q8UB1024 | 2 | prose2 | 448.08 | 55.48 | 65.3 | 13.878 | 14.749 | 779.4 | 0 | True |
| 12-10 18:47 | Q8UB1024 | 2 | retrieval1 | 527.48 | 59.92 | 75.4 | 13.878 | 14.899 | 1385.2 | 3 | True |
| 12-10 18:48 | Q8UB1024 | 2 | retrieval2 | 523.23 | 60.36 | 74.1 | 13.878 | 14.994 | 1786.2 | 3 | True |
| 12-10 18:49 | Q8UB1024 | 3 | json1 | 454.83 | 58.71 | 70.6 | 13.878 | 14.772 | 472.6 | 0 | True |
| 12-10 18:49 | Q8UB1024 | 3 | json2 | 453.88 | 65.75 | 85.1 | 13.878 | 14.802 | 1179.4 | 3 | True |
| 12-10 18:49 | Q8UB1024 | 3 | prose1 | 447.47 | 54.19 | 63.3 | 13.878 | 14.813 | 786.8 | 0 | True |
| 12-10 18:50 | Q8UB1024 | 3 | prose2 | 446.0 | 56.54 | 67.4 | 13.878 | 14.8 | 1605.0 | 0 | True |
| 12-10 18:49 | Q8UB1024 | 3 | retrieval1 | 526.99 | 57.52 | 68.9 | 13.878 | 14.759 | 298.5 | 3 | True |
| 12-10 18:49 | Q8UB1024 | 3 | retrieval2 | 527.41 | 60.49 | 74.1 | 13.878 | 14.762 | 99.8 | 3 | True |
| 12-10 18:06 | UB1024 | 1 | json1 | 404.75 | 58.6 | 71.8 | 13.683 | 15.145 | 7723.1 | 0 | True |
| 12-10 18:06 | UB1024 | 1 | json2 | 450.75 | 49.82 | 55.6 | 13.683 | 15.103 | 1119.9 | 0 | True |
| 12-10 18:06 | UB1024 | 1 | prose1 | 438.67 | 49.38 | 55.1 | 13.683 | 15.113 | 4830.8 | 0 | True |
| 12-10 18:06 | UB1024 | 1 | prose2 | 443.69 | 58.6 | 71.4 | 13.683 | 15.121 | 1142.9 | 0 | True |
| 12-10 18:05 | UB1024 | 1 | retrieval1 | 280.66 | 51.85 | 68.9 | 13.683 | 15.303 | 51377.4 | 3 | True |
| 12-10 18:06 | UB1024 | 1 | retrieval2 | 522.47 | 57.58 | 68.9 | 13.683 | 15.171 | 8454.4 | 3 | True |
| 12-10 18:07 | UB1024 | 2 | json1 | 453.43 | 53.39 | 62.5 | 13.683 | 15.016 | 1154.0 | 0 | True |
| 12-10 18:07 | UB1024 | 2 | json2 | 454.52 | 67.86 | 89.5 | 13.683 | 14.954 | 1889.6 | 3 | True |
| 12-10 18:08 | UB1024 | 2 | prose1 | 445.92 | 55.34 | 67.9 | 13.683 | 15.017 | 2801.1 | 0 | True |
| 12-10 18:08 | UB1024 | 2 | prose2 | 443.17 | 53.04 | 61.3 | 13.683 | 14.928 | 1111.4 | 0 | True |
| 12-10 18:07 | UB1024 | 2 | retrieval1 | 515.84 | 56.64 | 68.9 | 13.683 | 15.298 | 15445.9 | 3 | True |
| 12-10 18:07 | UB1024 | 2 | retrieval2 | 520.03 | 56.88 | 68.9 | 13.683 | 14.976 | 275.8 | 3 | True |
| 12-10 18:08 | UB1024 | 3 | json1 | 453.68 | 59.27 | 72.6 | 13.683 | 14.659 | 2764.4 | 0 | True |
| 12-10 18:09 | UB1024 | 3 | json2 | 453.24 | 57.88 | 69.5 | 13.683 | 14.696 | 2674.7 | 0 | True |
| 12-10 18:09 | UB1024 | 3 | prose1 | 443.04 | 49.87 | 54.7 | 13.683 | 14.694 | 1627.0 | 0 | True |
| 12-10 18:09 | UB1024 | 3 | prose2 | 443.55 | 54.44 | 63.0 | 13.683 | 14.707 | 839.6 | 0 | True |
| 12-10 18:08 | UB1024 | 3 | retrieval1 | 519.98 | 56.97 | 68.9 | 13.683 | 14.921 | 553.9 | 3 | True |
| 12-10 18:08 | UB1024 | 3 | retrieval2 | 520.42 | 57.21 | 68.9 | 13.683 | 14.64 | 98.5 | 3 | True |

### TITAN ENGINE Phase 1 draft-path @32K (72 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-11 14:08 | Q8UB1024 | 1 | json1 | 332.37 | 63.09 | 96.1 | 13.939 | 15.168 | 5735.3 | 3 | True |
| 12-11 14:09 | Q8UB1024 | 1 | json2 | 427.49 | 52.29 | 68.7 | 13.939 | 15.067 | 10002.1 | 0 | True |
| 12-11 14:09 | Q8UB1024 | 1 | prose1 | 425.72 | 44.17 | 56.9 | 13.941 | 15.147 | 14310.7 | 0 | True |
| 12-11 14:09 | Q8UB1024 | 1 | prose2 | 443.73 | 52.44 | 69.0 | 13.941 | 15.089 | 7285.0 | 0 | True |
| 12-11 14:08 | Q8UB1024 | 1 | retrieval1 | 253.12 | 43.32 | 68.9 | 13.939 | 15.326 | 57584.6 | 3 | True |
| 12-11 14:08 | Q8UB1024 | 1 | retrieval2 | 524.01 | 55.64 | 68.9 | 13.939 | 15.151 | 17730.7 | 3 | True |
| 12-11 14:10 | Q8UB1024 | 2 | json1 | 452.27 | 46.26 | 60.6 | 13.941 | 14.974 | 5704.2 | 0 | True |
| 12-11 14:10 | Q8UB1024 | 2 | json2 | 455.31 | 58.48 | 88.4 | 13.941 | 14.991 | 1472.4 | 3 | True |
| 12-11 14:10 | Q8UB1024 | 2 | prose1 | 440.16 | 49.11 | 64.6 | 13.941 | 15.053 | 1686.1 | 0 | True |
| 12-11 14:10 | Q8UB1024 | 2 | prose2 | 419.17 | 54.22 | 69.3 | 13.941 | 15.103 | 2715.6 | 0 | True |
| 12-11 14:09 | Q8UB1024 | 2 | retrieval1 | 518.88 | 55.11 | 75.4 | 13.941 | 15.001 | 4470.9 | 3 | True |
| 12-11 14:09 | Q8UB1024 | 2 | retrieval2 | 527.28 | 58.75 | 74.1 | 13.941 | 14.991 | 4549.1 | 3 | True |
| 12-11 14:11 | Q8UB1024 | 3 | json1 | 455.19 | 49.38 | 61.3 | 13.941 | 14.298 | 710.3 | 0 | True |
| 12-11 14:11 | Q8UB1024 | 3 | json2 | 453.74 | 67.83 | 93.6 | 13.941 | 14.298 | 603.4 | 3 | True |
| 12-11 14:11 | Q8UB1024 | 3 | prose1 | 441.49 | 59.61 | 76.3 | 13.941 | 14.306 | 421.2 | 0 | True |
| 12-11 14:12 | Q8UB1024 | 3 | prose2 | 444.81 | 53.48 | 67.2 | 13.941 | 14.341 | 489.0 | 0 | True |
| 12-11 14:11 | Q8UB1024 | 3 | retrieval1 | 529.66 | 56.31 | 68.9 | 13.941 | 14.925 | 194.9 | 3 | True |
| 12-11 14:11 | Q8UB1024 | 3 | retrieval2 | 528.55 | 60.08 | 74.1 | 13.941 | 14.308 | 116.6 | 3 | True |
| 12-11 14:14 | Q8UB1024-dub256 | 1 | json1 | 343.76 | 43.5 | 54.5 | 13.768 | 15.244 | 7231.2 | 0 | True |
| 12-11 14:14 | Q8UB1024-dub256 | 1 | json2 | 430.29 | 56.47 | 87.3 | 13.768 | 15.114 | 2507.7 | 3 | True |
| 12-11 14:15 | Q8UB1024-dub256 | 1 | prose1 | 424.83 | 53.11 | 69.9 | 13.768 | 15.093 | 4929.9 | 0 | True |
| 12-11 14:15 | Q8UB1024-dub256 | 1 | prose2 | 437.06 | 45.01 | 55.6 | 13.77 | 15.073 | 19737.4 | 0 | True |
| 12-11 14:14 | Q8UB1024-dub256 | 1 | retrieval1 | 261.82 | 43.37 | 66.7 | 13.768 | 15.269 | 52571.6 | 3 | True |
| 12-11 14:14 | Q8UB1024-dub256 | 1 | retrieval2 | 512.92 | 45.02 | 62.5 | 13.768 | 15.111 | 17916.3 | 3 | True |
| 12-11 14:16 | Q8UB1024-dub256 | 2 | json1 | 446.92 | 53.45 | 68.7 | 13.77 | 14.921 | 1523.4 | 0 | True |
| 12-11 14:16 | Q8UB1024-dub256 | 2 | json2 | 446.32 | 65.4 | 93.6 | 13.77 | 14.922 | 13296.6 | 3 | True |
| 12-11 14:16 | Q8UB1024-dub256 | 2 | prose1 | 440.53 | 49.14 | 63.0 | 13.77 | 14.914 | 8422.3 | 0 | True |
| 12-11 14:16 | Q8UB1024-dub256 | 2 | prose2 | 441.59 | 54.94 | 72.8 | 13.77 | 14.924 | 1528.7 | 0 | True |
| 12-11 14:15 | Q8UB1024-dub256 | 2 | retrieval1 | 518.79 | 54.34 | 75.4 | 13.77 | 14.911 | 7371.4 | 3 | True |
| 12-11 14:15 | Q8UB1024-dub256 | 2 | retrieval2 | 520.48 | 56.3 | 68.9 | 13.77 | 14.921 | 1225.4 | 3 | True |
| 12-11 14:17 | Q8UB1024-dub256 | 3 | json1 | 409.97 | 66.12 | 90.4 | 13.77 | 14.926 | 2875.2 | 3 | True |
| 12-11 14:17 | Q8UB1024-dub256 | 3 | json2 | 431.98 | 65.13 | 92.1 | 13.77 | 14.819 | 7164.3 | 3 | True |
| 12-11 14:17 | Q8UB1024-dub256 | 3 | prose1 | 439.82 | 57.57 | 74.5 | 13.77 | 14.779 | 717.3 | 0 | True |
| 12-11 14:17 | Q8UB1024-dub256 | 3 | prose2 | 443.89 | 53.6 | 68.4 | 13.77 | 14.775 | 1529.1 | 0 | True |
| 12-11 14:16 | Q8UB1024-dub256 | 3 | retrieval1 | 520.09 | 58.69 | 74.1 | 13.77 | 14.906 | 2971.1 | 3 | True |
| 12-11 14:17 | Q8UB1024-dub256 | 3 | retrieval2 | 501.7 | 57.71 | 74.1 | 13.77 | 14.986 | 33549.3 | 3 | True |
| 12-11 14:20 | Q8UB1024-poll100 | 1 | json1 | 341.04 | 49.56 | 65.4 | 13.939 | 15.139 | 9608.9 | 0 | True |
| 12-11 14:20 | Q8UB1024-poll100 | 1 | json2 | 429.0 | 61.78 | 91.2 | 13.941 | 14.952 | 4493.7 | 3 | True |
| 12-11 14:20 | Q8UB1024-poll100 | 1 | prose1 | 429.9 | 52.64 | 64.8 | 13.941 | 14.963 | 1748.8 | 0 | True |
| 12-11 14:21 | Q8UB1024-poll100 | 1 | prose2 | 448.28 | 53.43 | 68.4 | 13.941 | 14.979 | 1562.3 | 0 | True |
| 12-11 14:19 | Q8UB1024-poll100 | 1 | retrieval1 | 259.06 | 44.72 | 68.9 | 13.939 | 15.223 | 52858.8 | 3 | True |
| 12-11 14:20 | Q8UB1024-poll100 | 1 | retrieval2 | 515.44 | 53.62 | 68.9 | 13.939 | 15.159 | 7986.7 | 3 | True |
| 12-11 14:21 | Q8UB1024-poll100 | 2 | json1 | 453.26 | 48.88 | 57.5 | 13.941 | 14.884 | 1198.2 | 0 | True |
| 12-11 14:21 | Q8UB1024-poll100 | 2 | json2 | 458.06 | 69.4 | 95.8 | 13.941 | 14.897 | 2547.3 | 3 | True |
| 12-11 14:22 | Q8UB1024-poll100 | 2 | prose1 | 445.17 | 52.6 | 67.5 | 13.941 | 14.983 | 13069.7 | 0 | True |
| 12-11 14:22 | Q8UB1024-poll100 | 2 | prose2 | 447.51 | 37.69 | 44.2 | 13.941 | 15.014 | 5443.5 | 3 | True |
| 12-11 14:21 | Q8UB1024-poll100 | 2 | retrieval1 | 527.45 | 57.73 | 75.4 | 13.941 | 14.83 | 14855.7 | 3 | True |
| 12-11 14:21 | Q8UB1024-poll100 | 2 | retrieval2 | 528.77 | 58.51 | 74.1 | 13.941 | 14.891 | 7693.5 | 3 | True |
| 12-11 14:23 | Q8UB1024-poll100 | 3 | json1 | 438.16 | 52.98 | 62.5 | 13.941 | 14.905 | 508.4 | 0 | True |
| 12-11 14:23 | Q8UB1024-poll100 | 3 | json2 | 448.1 | 67.6 | 88.4 | 13.941 | 14.914 | 2957.6 | 3 | True |
| 12-11 14:23 | Q8UB1024-poll100 | 3 | prose1 | 446.67 | 53.39 | 63.0 | 13.941 | 14.92 | 1072.4 | 0 | True |
| 12-11 14:23 | Q8UB1024-poll100 | 3 | prose2 | 448.96 | 58.96 | 73.3 | 13.941 | 14.898 | 536.3 | 0 | True |
| 12-11 14:22 | Q8UB1024-poll100 | 3 | retrieval1 | 523.27 | 56.67 | 68.9 | 13.941 | 15.014 | 3878.7 | 3 | True |
| 12-11 14:22 | Q8UB1024-poll100 | 3 | retrieval2 | 514.27 | 58.17 | 74.1 | 13.941 | 14.83 | 743.8 | 3 | True |
| 12-11 14:25 | Q8UB1024-psplit25 | 1 | json1 | 388.91 | 64.43 | 91.5 | 13.939 | 15.105 | 6007.8 | 3 | True |
| 12-11 14:25 | Q8UB1024-psplit25 | 1 | json2 | 437.75 | 68.41 | 92.4 | 13.939 | 14.745 | 913.9 | 3 | True |
| 12-11 14:26 | Q8UB1024-psplit25 | 1 | prose1 | 434.3 | 47.22 | 56.8 | 13.939 | 14.689 | 2997.7 | 0 | True |
| 12-11 14:26 | Q8UB1024-psplit25 | 1 | prose2 | 445.96 | 52.38 | 63.7 | 13.939 | 14.715 | 1251.4 | 0 | True |
| 12-11 14:25 | Q8UB1024-psplit25 | 1 | retrieval1 | 281.64 | 50.37 | 68.9 | 13.939 | 15.295 | 50974.2 | 3 | True |
| 12-11 14:25 | Q8UB1024-psplit25 | 1 | retrieval2 | 525.05 | 55.35 | 68.9 | 13.939 | 15.196 | 6784.1 | 3 | True |
| 12-11 14:27 | Q8UB1024-psplit25 | 2 | json1 | 454.26 | 53.72 | 64.9 | 13.941 | 14.933 | 14035.5 | 0 | True |
| 12-11 14:27 | Q8UB1024-psplit25 | 2 | json2 | 455.68 | 54.72 | 69.5 | 13.941 | 14.981 | 6383.8 | 0 | True |
| 12-11 14:27 | Q8UB1024-psplit25 | 2 | prose1 | 443.96 | 57.65 | 72.2 | 13.941 | 14.977 | 3263.2 | 0 | True |
| 12-11 14:27 | Q8UB1024-psplit25 | 2 | prose2 | 446.07 | 55.99 | 70.8 | 13.941 | 14.979 | 1691.4 | 0 | True |
| 12-11 14:26 | Q8UB1024-psplit25 | 2 | retrieval1 | 528.74 | 57.65 | 75.4 | 13.941 | 14.712 | 889.6 | 3 | True |
| 12-11 14:26 | Q8UB1024-psplit25 | 2 | retrieval2 | 527.84 | 58.57 | 74.1 | 13.941 | 14.791 | 1788.7 | 3 | True |
| 12-11 14:28 | Q8UB1024-psplit25 | 3 | json1 | 455.07 | 52.0 | 62.1 | 13.941 | 14.908 | 958.8 | 0 | True |
| 12-11 14:28 | Q8UB1024-psplit25 | 3 | json2 | 457.29 | 51.11 | 60.8 | 13.941 | 14.908 | 1223.3 | 1 | True |
| 12-11 14:28 | Q8UB1024-psplit25 | 3 | prose1 | 446.17 | 48.57 | 58.7 | 13.941 | 14.967 | 18550.0 | 0 | True |
| 12-11 14:29 | Q8UB1024-psplit25 | 3 | prose2 | 446.05 | 37.41 | 41.6 | 13.941 | 15.044 | 4161.6 | 3 | True |
| 12-11 14:27 | Q8UB1024-psplit25 | 3 | retrieval1 | 528.72 | 59.88 | 74.1 | 13.941 | 14.907 | 244.1 | 3 | True |
| 12-11 14:28 | Q8UB1024-psplit25 | 3 | retrieval2 | 528.03 | 59.53 | 74.1 | 13.941 | 14.934 | 3121.9 | 3 | True |

### F16 KV + ub1024@256K (39 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-10 17:05 | A1-f16-51k-n24 | - | json1 | 195.4 | 55.75 | 86.2 | 13.222 | 15.187 | 5861.3 | 3 | True |
| 12-10 17:05 | A1-f16-51k-n24 | - | json2 | 241.8 | 62.14 | 93.3 | 13.222 | 15.134 | 55575.4 | 3 | True |
| 12-10 17:05 | A1-f16-51k-n24 | - | prose1 | 216.01 | 50.55 | 67.5 | 13.222 | 15.299 | 25622.7 | 0 | True |
| 12-10 17:05 | A1-f16-51k-n24 | - | prose2 | 238.4 | 49.1 | 63.0 | 13.222 | 14.971 | 6109.7 | 0 | True |
| 12-10 17:04 | A1-f16-51k-n24 | - | retrieval1 | 166.5 | 40.96 | 67.7 | 13.222 | 15.299 | 48455.5 | 3 | True |
| 12-10 17:04 | A1-f16-51k-n24 | - | retrieval2 | 278.65 | 59.42 | 84.9 | 13.222 | 15.272 | 10985.8 | 3 | True |
| 12-10 17:09 | A2-f16-51k-n26 | - | json1 | 171.27 | 58.67 | 93.3 | 12.312 | 15.123 | 7875.4 | 3 | True |
| 12-10 17:09 | A2-f16-51k-n26 | - | json2 | 223.82 | 62.32 | 93.6 | 12.312 | 15.123 | 954.3 | 3 | True |
| 12-10 17:09 | A2-f16-51k-n26 | - | prose1 | 220.6 | 50.2 | 72.8 | 12.312 | 15.102 | 7882.0 | 0 | True |
| 12-10 17:09 | A2-f16-51k-n26 | - | prose2 | 207.96 | 38.86 | 65.5 | 12.312 | 15.112 | 34286.3 | 0 | True |
| 12-10 17:08 | A2-f16-51k-n26 | - | retrieval1 | 144.75 | 39.57 | 67.7 | 12.312 | 15.332 | 44659.4 | 3 | True |
| 12-10 17:08 | A2-f16-51k-n26 | - | retrieval2 | 243.13 | 52.16 | 84.9 | 12.312 | 15.336 | 21303.4 | 3 | True |
| 12-10 17:13 | A3-f16-102k-n26 | - | json1 | 153.05 | 53.65 | 93.0 | 13.762 | 15.282 | 9184.1 | 3 | True |
| 12-10 17:13 | A3-f16-102k-n26 | - | json2 | 223.67 | 50.58 | 72.8 | 13.762 | 15.16 | 2043.5 | 0 | True |
| 12-10 17:13 | A3-f16-102k-n26 | - | prose1 | 217.98 | 37.06 | 52.7 | 13.762 | 15.101 | 12320.9 | 3 | True |
| 12-10 17:14 | A3-f16-102k-n26 | - | prose2 | 207.4 | 51.34 | 68.4 | 13.762 | 15.101 | 3568.7 | 0 | True |
| 12-10 17:12 | A3-f16-102k-n26 | - | retrieval1 | 146.76 | 36.98 | 67.7 | 13.762 | 15.355 | 45195.8 | 3 | True |
| 12-10 17:12 | A3-f16-102k-n26 | - | retrieval2 | 233.45 | 45.85 | 84.9 | 13.762 | 15.303 | 24970.0 | 3 | True |
| 12-10 17:17 | A4-f16-102k-n28 | - | json1 | 114.28 | 49.29 | 94.6 | 12.851 | 15.304 | 30019.7 | 3 | True |
| 12-10 17:17 | A4-f16-102k-n28 | - | json2 | 200.69 | 51.57 | 88.1 | 12.851 | 15.25 | 4986.1 | 3 | True |
| 12-10 17:18 | A4-f16-102k-n28 | - | prose1 | 157.75 | 46.43 | 67.6 | 12.851 | 15.293 | 15429.4 | 0 | True |
| 12-10 17:18 | A4-f16-102k-n28 | - | prose2 | 204.57 | 50.04 | 74.1 | 12.851 | 15.267 | 9714.2 | 0 | True |
| 12-10 17:16 | A4-f16-102k-n28 | - | retrieval1 | 133.7 | 34.59 | 67.7 | 12.851 | 15.303 | 44067.9 | 3 | True |
| 12-10 17:17 | A4-f16-102k-n28 | - | retrieval2 | 190.1 | 43.01 | 84.9 | 12.851 | 15.308 | 24596.4 | 3 | True |
| 12-10 17:21 | A5-Kf16Vq8-102k-n24 | - | json1 | 212.2 | 56.96 | 85.4 | 14.209 | 15.184 | 8142.8 | 3 | True |
| 12-10 17:21 | A5-Kf16Vq8-102k-n24 | - | json2 | 230.07 | 62.01 | 85.4 | 14.209 | 15.083 | 10516.1 | 3 | True |
| 12-10 17:21 | A5-Kf16Vq8-102k-n24 | - | prose1 | 235.08 | 55.42 | 72.0 | 14.209 | 15.018 | 685.8 | 0 | True |
| 12-10 17:22 | A5-Kf16Vq8-102k-n24 | - | prose2 | 235.64 | 54.47 | 71.6 | 14.209 | 15.035 | 12232.3 | 0 | True |
| 12-10 17:20 | A5-Kf16Vq8-102k-n24 | - | retrieval1 | 174.77 | 45.96 | 67.7 | 14.207 | 15.304 | 48587.3 | 3 | True |
| 12-10 17:21 | A5-Kf16Vq8-102k-n24 | - | retrieval2 | 275.5 | 52.64 | 72.9 | 14.209 | 15.227 | 34233.0 | 3 | True |
| 12-10 17:26 | B0-256k-ub512 | - | json1 | 205.22 | 31.18 | None | 12.14 | 15.249 | 9236.8 | 3 | True |
| 12-10 17:26 | B0-256k-ub512 | - | prose1 | 204.08 | 31.31 | None | 12.14 | 15.25 | 35015.5 | 0 | True |
| 12-10 17:24 | B0-256k-ub512 | - | retrieval1 | 196.17 | 30.1 | None | 12.14 | 15.305 | 45715.7 | 3 | True |
| 12-10 17:25 | B0-256k-ub512 | - | retrieval2 | 252.33 | 29.5 | None | 12.14 | 15.199 | 42659.0 | 3 | True |
| 12-10 17:29 | B1-256k-ub1024 | - | json1 | 301.22 | 31.91 | None | 12.632 | 15.27 | 8294.6 | 0 | True |
| 12-10 17:29 | B1-256k-ub1024 | - | prose1 | 352.93 | 31.71 | None | 12.633 | 15.204 | 4357.3 | 0 | True |
| 12-10 17:28 | B1-256k-ub1024 | - | retrieval1 | 285.56 | 29.09 | None | 12.632 | 15.373 | 51234.4 | 3 | True |
| 12-10 17:29 | B1-256k-ub1024 | - | retrieval2 | 417.99 | 31.08 | None | 12.632 | 15.252 | 19877.9 | 3 | True |
| 12-10 17:32 | B1-256k-ub1024 | - | retrieval64k | 383.18 | 28.08 | None | 12.727 | 15.32 | 33400.2 | 3 | True |

### 256K MTP partial (mtp256) (2 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-09 23:44 |  | - | json | 137.53 | 27.25 | None | 13.592 | 15.346 | 68497.7 | 3 | True |
| 12-09 23:46 |  | - | prose | 175.87 | 25.43 | None | 13.753 | 15.336 | 79046.4 | 0 | True |

### ncmoe ladder @32K q8_0 (40 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-11 14:51 | Q8-NC17 | 99 | json1 | 89.55 | 34.62 | 94.2 | 14.391 | 15.058 | 23550.2 | 3 | True |
| 12-11 14:50 | Q8-NC17 | 99 | retrieval2 | 87.91 | 30.85 | 84.9 | 14.393 | 15.308 | 54107.0 | 3 | True |
| 12-11 14:47 | Q8-NC19 | 99 | json1 | 87.83 | 41.15 | 89.8 | 14.22 | 15.298 | 25335.7 | 3 | True |
| 12-11 14:46 | Q8-NC19 | 99 | retrieval2 | 211.11 | 55.02 | 84.9 | 14.372 | 15.362 | 58442.1 | 3 | True |
| 12-11 15:05 | Q8-NC23 | 1 | json1 | 206.5 | 60.0 | 89.0 | 12.792 | 15.024 | 73933.7 | 3 | True |
| 12-11 15:05 | Q8-NC23 | 1 | json2 | 239.32 | 57.35 | 80.1 | 12.794 | 14.895 | 2240.2 | 0 | True |
| 12-11 15:05 | Q8-NC23 | 1 | prose1 | 240.86 | 43.0 | 54.5 | 12.794 | 14.925 | 10832.7 | 0 | True |
| 12-11 15:05 | Q8-NC23 | 1 | prose2 | 242.37 | 48.85 | 64.2 | 12.794 | 14.93 | 4070.1 | 0 | True |
| 12-11 15:04 | Q8-NC23 | 1 | retrieval1 | 183.74 | 57.42 | 83.3 | 12.791 | 15.165 | 45172.2 | 3 | True |
| 12-11 15:04 | Q8-NC23 | 1 | retrieval2 | 273.85 | 58.99 | 83.3 | 12.791 | 15.135 | 13766.1 | 3 | True |
| 12-11 15:06 | Q8-NC23 | 2 | json1 | 249.21 | 66.29 | 95.5 | 12.794 | 14.796 | 1171.1 | 3 | True |
| 12-11 15:07 | Q8-NC23 | 2 | json2 | 236.19 | 56.58 | 75.9 | 12.794 | 14.887 | 3193.8 | 0 | True |
| 12-11 15:07 | Q8-NC23 | 2 | prose1 | 246.1 | 52.48 | 66.8 | 12.794 | 14.884 | 5033.9 | 0 | True |
| 12-11 15:07 | Q8-NC23 | 2 | prose2 | 248.15 | 53.3 | 67.9 | 12.794 | 14.87 | 948.4 | 0 | True |
| 12-11 15:06 | Q8-NC23 | 2 | retrieval1 | 287.92 | 55.67 | 83.3 | 12.794 | 14.861 | 562.3 | 3 | True |
| 12-11 15:06 | Q8-NC23 | 2 | retrieval2 | 286.76 | 60.79 | 83.3 | 12.794 | 14.773 | 7114.5 | 3 | True |
| 12-11 15:08 | Q8-NC23 | 3 | json1 | 237.77 | 49.11 | 62.1 | 12.794 | 14.829 | 1177.8 | 0 | True |
| 12-11 15:09 | Q8-NC23 | 3 | json2 | 247.78 | 46.68 | 61.0 | 12.794 | 14.867 | 2883.8 | 0 | True |
| 12-11 15:09 | Q8-NC23 | 3 | prose1 | 233.2 | 47.13 | 59.4 | 12.794 | 14.894 | 1832.8 | 0 | True |
| 12-11 15:09 | Q8-NC23 | 3 | prose2 | 251.82 | 56.2 | 74.5 | 12.794 | 14.877 | 731.1 | 0 | True |
| 12-11 15:08 | Q8-NC23 | 3 | retrieval1 | 291.65 | 61.44 | 83.3 | 12.794 | 14.87 | 326.7 | 3 | True |
| 12-11 15:08 | Q8-NC23 | 3 | retrieval2 | 290.09 | 58.62 | 83.3 | 12.794 | 14.848 | 3241.5 | 3 | True |
| 12-11 14:56 | Q8-NC25 | 1 | json1 | 188.18 | 43.32 | 59.4 | 11.88 | 15.054 | 7741.1 | 0 | True |
| 12-11 14:56 | Q8-NC25 | 1 | json2 | 227.74 | 51.85 | 74.3 | 11.88 | 14.973 | 6147.4 | 0 | True |
| 12-11 14:57 | Q8-NC25 | 1 | prose1 | 212.24 | 41.76 | 61.8 | 11.88 | 15.037 | 44133.0 | 0 | True |
| 12-11 14:57 | Q8-NC25 | 1 | prose2 | 232.3 | 46.58 | 64.2 | 11.882 | 15.014 | 2085.7 | 0 | True |
| 12-11 14:55 | Q8-NC25 | 1 | retrieval1 | 158.26 | 48.86 | 83.3 | 11.88 | 15.215 | 53522.0 | 3 | True |
| 12-11 14:56 | Q8-NC25 | 1 | retrieval2 | 250.17 | 55.79 | 83.3 | 11.88 | 15.126 | 15519.5 | 3 | True |
| 12-11 14:58 | Q8-NC25 | 2 | json1 | 171.55 | 60.56 | 95.2 | 11.882 | 15.088 | 21682.0 | 0 | True |
| 12-11 14:59 | Q8-NC25 | 2 | json2 | 231.74 | 48.33 | 65.5 | 11.882 | 15.08 | 3799.3 | 0 | True |
| 12-11 14:59 | Q8-NC25 | 2 | prose1 | 200.57 | 40.33 | 55.5 | 11.882 | 15.16 | 44462.8 | 0 | True |
| 12-11 14:59 | Q8-NC25 | 2 | prose2 | 222.32 | 46.03 | 68.5 | 11.882 | 15.137 | 28548.5 | 0 | True |
| 12-11 14:58 | Q8-NC25 | 2 | retrieval1 | 250.29 | 56.88 | 83.3 | 11.882 | 15.163 | 7200.3 | 3 | True |
| 12-11 14:58 | Q8-NC25 | 2 | retrieval2 | 245.03 | 56.66 | 83.3 | 11.882 | 15.354 | 40817.6 | 3 | True |
| 12-11 15:01 | Q8-NC25 | 3 | json1 | 170.75 | 58.42 | 91.0 | 11.882 | 15.054 | 21742.3 | 3 | True |
| 12-11 15:01 | Q8-NC25 | 3 | json2 | 226.99 | 63.37 | 93.3 | 11.882 | 14.624 | 10400.8 | 3 | True |
| 12-11 15:01 | Q8-NC25 | 3 | prose1 | 225.95 | 51.56 | 69.8 | 11.882 | 14.686 | 3589.2 | 0 | True |
| 12-11 15:02 | Q8-NC25 | 3 | prose2 | 231.38 | 50.57 | 67.4 | 11.882 | 14.734 | 5983.7 | 0 | True |
| 12-11 15:00 | Q8-NC25 | 3 | retrieval1 | 218.27 | 50.44 | 83.3 | 11.882 | 15.151 | 27162.3 | 3 | True |
| 12-11 15:01 | Q8-NC25 | 3 | retrieval2 | 210.84 | 51.46 | 83.3 | 11.882 | 15.217 | 39184.6 | 3 | True |

### Process tuning A/B @32K (8 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-11 15:19 | CTL | 99 | json1 | 227.91 | 53.55 | 67.2 | 13.704 | 15.098 | 6951.0 | 0 | True |
| 12-11 15:19 | CTL | 99 | retrieval2 | 195.75 | 59.42 | 84.9 | 13.702 | 15.295 | 48192.6 | 3 | True |
| 12-11 15:12 | PIN | 99 | json1 | 230.75 | 52.47 | 67.9 | 13.704 | 15.116 | 8154.2 | 0 | True |
| 12-11 15:12 | PIN | 99 | retrieval2 | 191.43 | 58.22 | 84.9 | 13.702 | 15.215 | 45493.0 | 3 | True |
| 12-11 15:14 | PINPRIO | 99 | json1 | 231.91 | 49.52 | 60.3 | 13.704 | 15.12 | 7817.5 | 0 | True |
| 12-11 15:14 | PINPRIO | 99 | retrieval2 | 192.87 | 59.18 | 84.9 | 13.702 | 15.183 | 44282.4 | 3 | True |
| 12-11 15:17 | PINPRIOWS | 99 | json1 | 227.47 | 46.16 | 54.2 | 13.704 | 15.131 | 12547.8 | 0 | True |
| 12-11 15:16 | PINPRIOWS | 99 | retrieval2 | 192.58 | 58.35 | 84.9 | 13.702 | 15.197 | 44879.4 | 3 | True |

### 256K probes (phase2k) (27 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-12 11:57 | P1-nc24-ub1024-off | 1 | json1 | 260.17 | 28.23 | None | 13.519 | 15.368 | 23049.3 | 3 | True |
| 12-12 11:57 | P1-nc24-ub1024-off | 1 | prose1 | 346.1 | 26.93 | None | 13.519 | 15.104 | 22928.5 | 3 | True |
| 12-12 11:56 | P1-nc24-ub1024-off | 1 | retrieval1 | 190.17 | 24.63 | None | 13.519 | 15.338 | 55094.4 | 3 | True |
| 12-12 11:56 | P1-nc24-ub1024-off | 1 | retrieval2 | 346.33 | 26.52 | None | 13.519 | 15.325 | 28244.4 | 3 | True |
| 12-12 11:58 | P1-nc24-ub1024-off | 2 | json1 | 393.27 | 26.89 | None | 13.519 | 15.056 | 20117.0 | 2 | True |
| 12-12 11:58 | P1-nc24-ub1024-off | 2 | prose1 | 348.35 | 30.28 | None | 13.519 | 15.056 | 12082.6 | 0 | True |
| 12-12 11:57 | P1-nc24-ub1024-off | 2 | retrieval1 | 432.42 | 29.43 | None | 13.519 | 14.909 | 26299.3 | 3 | True |
| 12-12 11:58 | P1-nc24-ub1024-off | 2 | retrieval2 | 464.34 | 30.29 | None | 13.519 | 14.93 | 2581.4 | 3 | True |
| 12-12 12:05 | P2-nc24-ub1024-d3 | 1 | json1 | 26.6 | 21.03 | 84.9 | 13.835 | 15.34 | 68414.7 | 3 | True |
| 12-12 12:06 | P2-nc24-ub1024-d3 | 1 | prose1 | 33.27 | 15.85 | 66.9 | 13.827 | 15.322 | 90522.0 | 0 | True |
| 12-12 12:02 | P2-nc24-ub1024-d3 | 1 | retrieval1 | 60.96 | 27.02 | 62.1 | 13.832 | 15.37 | 70433.5 | 3 | True |
| 12-12 12:03 | P2-nc24-ub1024-d3 | 1 | retrieval2 | 132.4 | 25.0 | 71.7 | 13.835 | 15.22 | 72084.2 | 3 | True |
| 12-12 12:17 | P2-nc24-ub1024-d3 | 2 | json1 | 25.51 | 7.84 | 58.2 | 13.46 | 15.365 | 63698.1 | 3 | True |
| 12-12 12:19 | P2-nc24-ub1024-d3 | 2 | prose1 | 30.79 | 8.36 | 73.3 | 13.46 | 15.348 | 180958.1 | 0 | True |
| 12-12 12:10 | P2-nc24-ub1024-d3 | 2 | retrieval1 | 29.9 | 11.38 | 70.0 | 13.829 | 15.321 | 90093.3 | 3 | True |
| 12-12 12:15 | P2-nc24-ub1024-d3 | 2 | retrieval2 | 30.68 | 6.79 | 86.5 | 13.829 | 15.381 | 169403.5 | 3 | True |
| 12-12 12:31 | P3-nc22-ub1024-d3 | 1 | json1 | 24.31 | 16.83 | 84.9 | 13.163 | 15.339 | 90479.0 | 3 | True |
| 12-12 12:32 | P3-nc22-ub1024-d3 | 1 | prose1 | 24.3 | 24.85 | 100.0 | 13.163 | 15.347 | 81496.6 | 0 | True |
| 12-12 12:25 | P3-nc22-ub1024-d3 | 1 | retrieval1 | 29.24 | 8.06 | 49.3 | 13.16 | 15.374 | 107481.6 | 3 | True |
| 12-12 12:29 | P3-nc22-ub1024-d3 | 1 | retrieval2 | 33.87 | 12.96 | 71.7 | 13.16 | 15.378 | 95718.1 | 3 | True |
| 12-12 12:45 | P3-nc22-ub1024-d3 | 2 | json1 | 19.83 | 13.6 | 89.0 | 13.163 | 15.37 | 110330.1 | 3 | True |
| 12-12 12:47 | P3-nc22-ub1024-d3 | 2 | prose1 | 20.93 | 13.43 | 72.3 | 13.163 | 15.367 | 80245.2 | 1 | True |
| 12-12 12:38 | P3-nc22-ub1024-d3 | 2 | retrieval1 | 24.54 | 11.95 | 86.5 | 13.163 | 15.368 | 82827.4 | 3 | True |
| 12-12 12:44 | P3-nc22-ub1024-d3 | 2 | retrieval2 | 23.74 | 6.83 | 75.4 | 13.163 | 15.38 | 130724.5 | 3 | True |
| 12-12 12:53 | P4-nc26-ub2048-off | 1 | json1 | 64.99 | 17.76 | None | 12.719 | 15.373 | 62799.9 | 3 | True |
| 12-12 12:51 | P4-nc26-ub2048-off | 1 | retrieval1 | 75.82 | 15.48 | None | 12.719 | 15.34 | 103743.5 | 3 | True |
| 12-12 12:52 | P4-nc26-ub2048-off | 1 | retrieval2 | 91.41 | 16.96 | None | 12.719 | 15.36 | 104460.3 | 3 | True |

### IQ2_XS bench @102K (phase3k) (64 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-13 13:09 | IQ2-NC13-1024 | 1 | json1 | 742.55 | 63.49 | 63.3 | 10.929 | 15.074 | 21949.0 | 1 | True |
| 12-13 13:09 | IQ2-NC13-1024 | 1 | prose1 | 798.75 | 44.18 | 33.6 | 10.929 | 15.087 | 4579.7 | 3 | True |
| 12-13 13:08 | IQ2-NC13-1024 | 1 | retrieval1 | 637.21 | 63.65 | 64.1 | 10.929 | 15.143 | 47245.5 | 3 | True |
| 12-13 13:09 | IQ2-NC13-1024 | 1 | retrieval2 | 925.46 | 59.42 | 55.7 | 10.929 | 15.12 | 3432.0 | 3 | True |
| 12-13 13:09 | IQ2-NC13-1024 | 2 | json1 | 840.34 | 65.39 | 63.3 | 10.929 | 14.975 | 1586.3 | 3 | True |
| 12-13 13:10 | IQ2-NC13-1024 | 2 | prose1 | 825.23 | 42.13 | 31.5 | 10.929 | 15.161 | 17115.0 | 3 | True |
| 12-13 13:09 | IQ2-NC13-1024 | 2 | retrieval1 | 924.61 | 60.01 | 55.7 | 10.929 | 15.002 | 2357.8 | 3 | True |
| 12-13 13:09 | IQ2-NC13-1024 | 2 | retrieval2 | 925.16 | 60.37 | 55.7 | 10.929 | 15.002 | 15050.9 | 3 | True |
| 12-13 13:07 | IQ2-NC13-512 | 1 | json1 | 460.81 | 59.98 | 58.7 | 10.392 | 15.137 | 7353.0 | 3 | True |
| 12-13 13:07 | IQ2-NC13-512 | 1 | prose1 | 502.05 | 59.81 | 55.9 | 10.392 | 15.136 | 16186.8 | 1 | True |
| 12-13 13:06 | IQ2-NC13-512 | 1 | retrieval1 | 430.84 | 56.17 | 52.1 | 10.39 | 15.196 | 46399.1 | 0 | True |
| 12-13 13:06 | IQ2-NC13-512 | 1 | retrieval2 | 584.55 | 55.54 | 52.1 | 10.391 | 15.174 | 2463.0 | 0 | True |
| 12-13 13:07 | IQ2-NC13-512 | 2 | json1 | 518.05 | 60.35 | 56.7 | 10.392 | 14.971 | 2232.0 | 3 | True |
| 12-13 13:08 | IQ2-NC13-512 | 2 | prose1 | 506.67 | 43.8 | 33.4 | 10.392 | 14.984 | 4242.2 | 3 | True |
| 12-13 13:07 | IQ2-NC13-512 | 2 | retrieval1 | 584.96 | 57.53 | 52.1 | 10.392 | 15.029 | 1447.1 | 0 | True |
| 12-13 13:07 | IQ2-NC13-512 | 2 | retrieval2 | 584.65 | 57.8 | 52.1 | 10.392 | 14.992 | 5828.3 | 0 | True |
| 12-13 13:11 | IQ2-NC17-1024 | 1 | json1 | 643.95 | 55.4 | 56.2 | 10.023 | 15.048 | 15204.2 | 2 | True |
| 12-13 13:11 | IQ2-NC17-1024 | 1 | prose1 | 702.9 | 39.96 | 32.8 | 10.023 | 15.124 | 31784.0 | 3 | True |
| 12-13 13:11 | IQ2-NC17-1024 | 1 | retrieval1 | 517.78 | 55.22 | 59.7 | 10.023 | 15.11 | 39855.8 | 3 | True |
| 12-13 13:11 | IQ2-NC17-1024 | 1 | retrieval2 | 818.81 | 52.15 | 52.1 | 10.023 | 15.057 | 2193.1 | 3 | True |
| 12-13 13:12 | IQ2-NC17-1024 | 2 | json1 | 736.57 | 57.92 | 59.8 | 10.023 | 14.967 | 5070.4 | 2 | True |
| 12-13 13:12 | IQ2-NC17-1024 | 2 | prose1 | 719.23 | 60.21 | 64.2 | 10.023 | 14.956 | 650.8 | 1 | True |
| 12-13 13:11 | IQ2-NC17-1024 | 2 | retrieval1 | 820.63 | 53.75 | 55.7 | 10.023 | 15.015 | 1273.4 | 3 | True |
| 12-13 13:11 | IQ2-NC17-1024 | 2 | retrieval2 | 821.81 | 55.45 | 55.7 | 10.023 | 15.003 | 510.4 | 3 | True |
| 12-13 13:04 | IQ2-NC17-512 | 1 | json1 | 399.73 | 55.26 | 59.3 | 9.485 | 15.203 | 6790.4 | 1 | True |
| 12-13 13:04 | IQ2-NC17-512 | 1 | prose1 | 425.29 | 48.52 | 48.7 | 9.485 | 15.132 | 15698.6 | 3 | True |
| 12-13 13:04 | IQ2-NC17-512 | 1 | retrieval1 | 368.57 | 50.39 | 52.1 | 9.484 | 15.297 | 38348.2 | 0 | True |
| 12-13 13:04 | IQ2-NC17-512 | 1 | retrieval2 | 497.92 | 51.34 | 52.1 | 9.484 | 15.202 | 1099.6 | 0 | True |
| 12-13 13:05 | IQ2-NC17-512 | 2 | json1 | 435.3 | 55.37 | 63.2 | 9.485 | 14.622 | 1832.4 | 3 | True |
| 12-13 13:05 | IQ2-NC17-512 | 2 | prose1 | 430.55 | 55.56 | 62.0 | 9.485 | 14.241 | 1518.0 | 3 | True |
| 12-13 13:05 | IQ2-NC17-512 | 2 | retrieval1 | 493.4 | 50.17 | 52.1 | 9.485 | 15.059 | 16659.8 | 0 | True |
| 12-13 13:05 | IQ2-NC17-512 | 2 | retrieval2 | 496.46 | 51.41 | 52.1 | 9.485 | 14.425 | 26477.2 | 0 | True |
| 12-13 13:01 | IQ2-NC21-512 | 1 | json1 | 335.89 | 43.25 | 60.6 | 8.576 | 15.273 | 15820.6 | 3 | True |
| 12-13 13:02 | IQ2-NC21-512 | 1 | prose1 | 365.82 | 36.38 | 35.9 | 8.576 | 13.93 | 3177.9 | 3 | True |
| 12-13 13:01 | IQ2-NC21-512 | 1 | retrieval1 | 316.09 | 44.35 | 52.1 | 8.575 | 15.287 | 36725.6 | 0 | True |
| 12-13 13:01 | IQ2-NC21-512 | 1 | retrieval2 | 416.36 | 44.28 | 52.1 | 8.575 | 15.186 | 22628.2 | 0 | True |
| 12-13 13:02 | IQ2-NC21-512 | 2 | json1 | 377.78 | 50.15 | 59.6 | 8.576 | 14.036 | 499.4 | 3 | True |
| 12-13 13:03 | IQ2-NC21-512 | 2 | prose1 | 370.75 | 52.62 | 67.2 | 8.576 | 13.998 | 4376.6 | 1 | True |
| 12-13 13:02 | IQ2-NC21-512 | 2 | retrieval1 | 427.11 | 46.1 | 52.1 | 8.576 | 14.082 | 12575.5 | 0 | True |
| 12-13 13:02 | IQ2-NC21-512 | 2 | retrieval2 | 431.14 | 45.7 | 52.1 | 8.576 | 14.009 | 1172.1 | 0 | True |
| 12-13 13:22 | IQ2-NC5-1024 | 1 | json1 | 1068.72 | 78.84 | 56.3 | 12.745 | 14.923 | 4446.5 | 3 | True |
| 12-13 13:22 | IQ2-NC5-1024 | 1 | prose1 | 1171.93 | 77.54 | 53.4 | 12.745 | 14.961 | 1593.3 | 1 | True |
| 12-13 13:22 | IQ2-NC5-1024 | 1 | retrieval1 | 1061.14 | 68.43 | 52.1 | 12.745 | 15.002 | 27820.5 | 0 | True |
| 12-13 13:22 | IQ2-NC5-1024 | 1 | retrieval2 | 1294.91 | 76.38 | 52.8 | 12.745 | 14.991 | 5347.5 | 0 | True |
| 12-13 13:22 | IQ2-NC5-1024 | 2 | json1 | 1196.3 | 76.19 | 56.1 | 12.745 | 14.9 | 414.1 | 1 | True |
| 12-13 13:23 | IQ2-NC5-1024 | 2 | prose1 | 1184.69 | 57.74 | 33.4 | 12.745 | 14.863 | 7814.8 | 3 | True |
| 12-13 13:22 | IQ2-NC5-1024 | 2 | retrieval1 | 1302.55 | 75.53 | 52.1 | 12.745 | 14.954 | 317.9 | 0 | True |
| 12-13 13:22 | IQ2-NC5-1024 | 2 | retrieval2 | 1305.41 | 76.11 | 52.1 | 12.745 | 14.911 | 14657.0 | 0 | True |
| 12-13 13:20 | IQ2-NC9-1024 | 1 | json1 | 843.78 | 63.88 | 59.8 | 11.836 | 15.036 | 45232.4 | 3 | True |
| 12-13 13:20 | IQ2-NC9-1024 | 1 | prose1 | 925.68 | 66.5 | 63.7 | 11.836 | 15.124 | 15174.7 | 0 | True |
| 12-13 13:20 | IQ2-NC9-1024 | 1 | retrieval1 | 757.53 | 57.69 | 52.1 | 11.836 | 15.113 | 83475.7 | 0 | True |
| 12-13 13:20 | IQ2-NC9-1024 | 1 | retrieval2 | 1096.86 | 63.01 | 52.1 | 11.836 | 14.857 | 1731.6 | 0 | True |
| 12-13 13:21 | IQ2-NC9-1024 | 2 | json1 | 989.9 | 70.97 | 67.0 | 11.836 | 14.688 | 8377.2 | 1 | True |
| 12-13 13:21 | IQ2-NC9-1024 | 2 | prose1 | 984.17 | 44.85 | 33.4 | 11.836 | 14.775 | 3648.2 | 3 | True |
| 12-13 13:20 | IQ2-NC9-1024 | 2 | retrieval1 | 1094.09 | 64.08 | 52.8 | 11.836 | 15.01 | 3142.2 | 0 | True |
| 12-13 13:21 | IQ2-NC9-1024 | 2 | retrieval2 | 1077.31 | 63.16 | 52.1 | 11.836 | 14.933 | 12383.5 | 0 | True |
| 12-13 13:24 | IQ2-NC9-512 | 1 | json1 | 590.04 | 62.03 | 48.3 | 11.298 | 14.973 | 6302.2 | 3 | True |
| 12-13 13:24 | IQ2-NC9-512 | 1 | prose1 | 629.58 | 72.7 | 62.5 | 11.298 | 14.941 | 5054.9 | 1 | True |
| 12-13 13:24 | IQ2-NC9-512 | 1 | retrieval1 | 594.34 | 64.26 | 52.1 | 11.297 | 15.089 | 31266.0 | 0 | True |
| 12-13 13:24 | IQ2-NC9-512 | 1 | retrieval2 | 719.01 | 65.78 | 52.1 | 11.297 | 15.087 | 9006.4 | 0 | True |
| 12-13 13:25 | IQ2-NC9-512 | 2 | json1 | 643.62 | 77.21 | 66.8 | 11.298 | 14.486 | 9781.3 | 1 | True |
| 12-13 13:25 | IQ2-NC9-512 | 2 | prose1 | 633.76 | 56.82 | 43.1 | 11.298 | 14.481 | 2604.6 | 3 | True |
| 12-13 13:24 | IQ2-NC9-512 | 2 | retrieval1 | 720.94 | 66.98 | 52.1 | 11.298 | 14.865 | 317.2 | 0 | True |
| 12-13 13:25 | IQ2-NC9-512 | 2 | retrieval2 | 719.84 | 65.53 | 52.1 | 11.298 | 14.477 | 189.7 | 0 | True |

### IQ3_S bench @102K (phase3k, partial) (70 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-13 14:05 | IQ3-NC13-1024 | 1 | json1 | 105.44 | 34.08 | 64.6 | 14.229 | 15.075 | 17229.0 | 3 | True |
| 12-13 14:05 | IQ3-NC13-1024 | 1 | prose1 | 115.91 | 32.8 | 59.2 | 14.229 | 14.459 | 2468.3 | 1 | True |
| 12-13 14:03 | IQ3-NC13-1024 | 1 | retrieval1 | 113.68 | 26.9 | 46.8 | 14.229 | 15.311 | 34586.1 | 3 | True |
| 12-13 14:04 | IQ3-NC13-1024 | 1 | retrieval2 | 114.89 | 27.82 | 46.8 | 14.229 | 15.111 | 12788.5 | 3 | True |
| 12-13 14:08 | IQ3-NC13-1024 | 2 | json1 | 116.24 | 34.1 | 63.0 | 14.229 | 14.616 | 23313.4 | 3 | True |
| 12-13 14:08 | IQ3-NC13-1024 | 2 | prose1 | 114.54 | 30.62 | 54.9 | 14.229 | 15.291 | 14111.1 | 0 | True |
| 12-13 14:06 | IQ3-NC13-1024 | 2 | retrieval1 | 124.49 | 28.2 | 46.8 | 14.229 | 14.966 | 23654.7 | 3 | True |
| 12-13 14:08 | IQ3-NC13-1024 | 2 | retrieval2 | 119.09 | 27.16 | 46.8 | 14.229 | 15.073 | 22017.1 | 3 | True |
| 12-13 13:58 | IQ3-NC13-512 | 1 | json1 | 340.56 | 11.13 | 60.5 | 13.949 | 14.802 | 15308.0 | 3 | True |
| 12-13 13:59 | IQ3-NC13-512 | 1 | prose1 | 332.6 | 8.12 | 35.5 | 13.949 | 15.164 | 15109.6 | 3 | True |
| 12-13 13:56 | IQ3-NC13-512 | 1 | retrieval1 | 90.54 | 27.73 | 50.0 | 14.309 | 15.324 | 62588.9 | 3 | True |
| 12-13 13:57 | IQ3-NC13-512 | 1 | retrieval2 | 102.45 | 9.62 | 50.0 | 14.309 | 15.136 | 22905.0 | 3 | True |
| 12-13 14:00 | IQ3-NC13-512 | 2 | json1 | 376.0 | 11.35 | 60.6 | 13.949 | 14.56 | 4146.8 | 3 | True |
| 12-13 14:01 | IQ3-NC13-512 | 2 | prose1 | 381.16 | 12.54 | 69.9 | 13.949 | 14.44 | 1067.2 | 1 | True |
| 12-13 13:59 | IQ3-NC13-512 | 2 | retrieval1 | 418.79 | 9.9 | 50.0 | 13.949 | 14.965 | 31050.4 | 3 | True |
| 12-13 14:00 | IQ3-NC13-512 | 2 | retrieval2 | 444.69 | 9.98 | 50.0 | 13.949 | 14.374 | 4418.5 | 3 | True |
| 12-13 14:10 | IQ3-NC17-1024 | 1 | json1 | 478.68 | 48.03 | 63.5 | 14.051 | 14.945 | 6613.0 | 3 | True |
| 12-13 14:10 | IQ3-NC17-1024 | 1 | prose1 | 572.81 | 51.24 | 68.7 | 14.051 | 14.862 | 27706.7 | 1 | True |
| 12-13 14:10 | IQ3-NC17-1024 | 1 | retrieval1 | 379.44 | 38.4 | 50.0 | 14.051 | 15.375 | 56296.7 | 3 | True |
| 12-13 14:10 | IQ3-NC17-1024 | 1 | retrieval2 | 657.78 | 46.71 | 53.5 | 14.051 | 14.753 | 14124.4 | 3 | True |
| 12-13 14:11 | IQ3-NC17-1024 | 2 | json1 | 597.32 | 47.83 | 59.4 | 14.051 | 15.017 | 26730.9 | 1 | True |
| 12-13 14:11 | IQ3-NC17-1024 | 2 | prose1 | 588.34 | 43.27 | 51.5 | 14.051 | 14.929 | 25263.5 | 0 | True |
| 12-13 14:11 | IQ3-NC17-1024 | 2 | retrieval1 | 669.48 | 41.9 | 50.0 | 14.051 | 15.043 | 24448.5 | 3 | True |
| 12-13 14:11 | IQ3-NC17-1024 | 2 | retrieval2 | 674.0 | 44.78 | 53.5 | 14.051 | 15.048 | 16642.4 | 3 | True |
| 12-13 13:52 | IQ3-NC17-512 | 1 | json1 | 324.66 | 53.49 | 67.2 | 13.547 | 14.963 | 9578.8 | 3 | True |
| 12-13 13:52 | IQ3-NC17-512 | 1 | prose1 | 335.64 | 46.66 | 52.4 | 13.547 | 14.971 | 1689.7 | 0 | True |
| 12-13 13:51 | IQ3-NC17-512 | 1 | retrieval1 | 286.98 | 44.66 | 48.1 | 13.547 | 15.132 | 50879.9 | 3 | True |
| 12-13 13:51 | IQ3-NC17-512 | 1 | retrieval2 | 398.21 | 44.53 | 48.1 | 13.547 | 14.937 | 13308.9 | 3 | True |
| 12-13 13:53 | IQ3-NC17-512 | 2 | json1 | 341.03 | 53.42 | 66.8 | 13.547 | 14.611 | 812.0 | 1 | True |
| 12-13 13:53 | IQ3-NC17-512 | 2 | prose1 | 335.73 | 41.13 | 43.7 | 13.547 | 14.68 | 2645.5 | 3 | True |
| 12-13 13:52 | IQ3-NC17-512 | 2 | retrieval1 | 389.49 | 42.56 | 45.6 | 13.547 | 14.884 | 12567.6 | 3 | True |
| 12-13 13:53 | IQ3-NC17-512 | 2 | retrieval2 | 390.32 | 44.64 | 48.7 | 13.547 | 14.592 | 374.2 | 3 | True |
| 12-13 13:48 | IQ3-NC21-512 | 1 | json1 | 260.89 | 44.97 | 62.7 | 12.145 | 14.936 | 7460.1 | 3 | True |
| 12-13 13:48 | IQ3-NC21-512 | 1 | prose1 | 286.4 | 35.59 | 41.7 | 12.145 | 14.925 | 2791.5 | 3 | True |
| 12-13 13:47 | IQ3-NC21-512 | 1 | retrieval1 | 241.41 | 39.74 | 51.4 | 12.145 | 15.32 | 67120.9 | 3 | True |
| 12-13 13:47 | IQ3-NC21-512 | 1 | retrieval2 | 334.75 | 38.4 | 48.1 | 12.145 | 15.115 | 15134.4 | 3 | True |
| 12-13 13:49 | IQ3-NC21-512 | 2 | json1 | 298.76 | 50.6 | 67.9 | 12.145 | 14.815 | 5597.4 | 3 | True |
| 12-13 13:49 | IQ3-NC21-512 | 2 | prose1 | 299.72 | 41.39 | 52.1 | 12.145 | 14.575 | 6572.1 | 0 | True |
| 12-13 13:48 | IQ3-NC21-512 | 2 | retrieval1 | 342.35 | 40.03 | 48.1 | 12.145 | 14.637 | 8143.7 | 3 | True |
| 12-13 13:49 | IQ3-NC21-512 | 2 | retrieval2 | 344.46 | 40.64 | 48.1 | 12.145 | 14.842 | 13426.1 | 3 | True |
| 12-13 15:42 | IQ3-NC3-1024 | 1 | json1 | 123.22 | 13.27 | 40.1 | 14.201 | 14.901 | 8283.8 | 0 | True |
| 12-13 15:43 | IQ3-NC3-1024 | 1 | prose1 | 130.95 | 11.66 | 33.3 | 14.201 | 14.985 | 11498.8 | 3 | True |
| 12-13 15:40 | IQ3-NC3-1024 | 1 | retrieval1 | 126.46 | 15.37 | 51.4 | 14.201 | 15.265 | 50152.3 | 0 | True |
| 12-13 15:41 | IQ3-NC3-1024 | 1 | retrieval2 | 130.83 | 16.16 | 54.9 | 14.201 | 14.987 | 20874.5 | 0 | True |
| 12-13 15:44 | IQ3-NC3-1024 | 2 | retrieval1 | 128.29 | 15.32 | 54.9 | 14.201 | 14.873 | 1749.0 | 0 | True |
| 12-13 15:45 | IQ3-NC3-1024 | 2 | retrieval2 | 127.65 | 14.97 | 54.9 | 14.201 | 15.013 | 5439.9 | 0 | True |
| 12-13 14:24 | IQ3-NC5-1024 | 1 | json1 | 127.48 | 9.82 | 64.5 | 13.579 | 14.34 | 52742.8 | 3 | True |
| 12-13 14:25 | IQ3-NC5-1024 | 1 | prose1 | 136.0 | 9.42 | 59.0 | 13.579 | 14.496 | 7612.8 | 0 | True |
| 12-13 14:22 | IQ3-NC5-1024 | 1 | retrieval1 | 127.07 | 28.46 | 78.6 | 13.966 | 15.007 | 46267.6 | 0 | True |
| 12-13 14:23 | IQ3-NC5-1024 | 1 | retrieval2 | 134.06 | 10.35 | 75.4 | 13.966 | 15.38 | 56698.7 | 0 | True |
| 12-13 14:28 | IQ3-NC5-1024 | 2 | json1 | 123.88 | 9.37 | 60.1 | 13.579 | 14.824 | 11683.7 | 3 | True |
| 12-13 15:28 | IQ3-NC5-1024 | 2 | prose1 | 110.39 | 20.3 | 50.3 | 14.011 | 15.314 | 35449.8 | 0 | True |
| 12-13 14:26 | IQ3-NC5-1024 | 2 | retrieval1 | 143.76 | 11.95 | 81.5 | 13.579 | 13.92 | 7389.6 | 0 | True |
| 12-13 14:27 | IQ3-NC5-1024 | 2 | retrieval2 | 131.34 | 10.68 | 75.4 | 13.579 | 14.884 | 19379.8 | 0 | True |
| 12-13 14:16 | IQ3-NC9-1024 | 1 | json1 | 109.96 | 25.48 | 60.4 | 14.189 | 14.108 | 17890.3 | 3 | True |
| 12-13 14:17 | IQ3-NC9-1024 | 1 | prose1 | 121.83 | 24.78 | 54.2 | 14.189 | 12.301 | 13595.1 | 0 | True |
| 12-13 14:14 | IQ3-NC9-1024 | 1 | retrieval1 | 97.05 | 15.26 | 52.1 | 14.189 | 15.378 | 65514.6 | 3 | True |
| 12-13 14:15 | IQ3-NC9-1024 | 1 | retrieval2 | 108.37 | 19.53 | 52.1 | 14.189 | 15.164 | 22020.5 | 3 | True |
| 12-13 14:19 | IQ3-NC9-1024 | 2 | json1 | 127.52 | 28.04 | 62.7 | 14.189 | 13.28 | 11885.9 | 3 | True |
| 12-13 14:20 | IQ3-NC9-1024 | 2 | prose1 | 119.93 | 19.24 | 56.8 | 14.189 | 14.808 | 22846.9 | 1 | True |
| 12-13 14:18 | IQ3-NC9-1024 | 2 | retrieval1 | 127.91 | 23.77 | 52.1 | 14.189 | 12.783 | 4305.1 | 3 | True |
| 12-13 14:19 | IQ3-NC9-1024 | 2 | retrieval2 | 133.21 | 23.63 | 52.1 | 14.189 | 12.865 | 34930.8 | 3 | True |
| 12-13 15:33 | IQ3-NC9-512 | 1 | json1 | 83.14 | 18.0 | 57.9 | 14.135 | 15.194 | 22591.5 | 1 | True |
| 12-13 15:33 | IQ3-NC9-512 | 1 | prose1 | 84.34 | 19.96 | 58.0 | 14.135 | 14.983 | 14158.0 | 0 | True |
| 12-13 15:31 | IQ3-NC9-512 | 1 | retrieval1 | 99.04 | 17.36 | 48.1 | 14.135 | 15.315 | 107575.9 | 3 | True |
| 12-13 15:32 | IQ3-NC9-512 | 1 | retrieval2 | 103.51 | 16.88 | 46.8 | 14.135 | 15.383 | 37765.6 | 3 | True |
| 12-13 15:37 | IQ3-NC9-512 | 2 | json1 | 96.09 | 20.4 | 65.7 | 14.135 | 13.024 | 2585.0 | 3 | True |
| 12-13 15:38 | IQ3-NC9-512 | 2 | prose1 | 94.63 | 22.43 | 72.8 | 14.135 | 13.844 | 12479.7 | 1 | True |
| 12-13 15:35 | IQ3-NC9-512 | 2 | retrieval1 | 95.23 | 16.45 | 46.8 | 14.135 | 15.005 | 6243.9 | 3 | True |
| 12-13 15:36 | IQ3-NC9-512 | 2 | retrieval2 | 101.81 | 16.19 | 46.8 | 14.135 | 13.294 | 2957.3 | 3 | True |

### Phase0 AD-IQ2 MMVQ/d1 A/B @102K (phase4q) (23 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-13 16:45 | AD2-base-NC13-1024-d1 | 1 | json1 | 558.77 | 30.28 | 88.2 | 10.926 | 15.0 | 13772.5 | 1 | True |
| 12-13 16:45 | AD2-base-NC13-1024-d1 | 1 | prose1 | 564.54 | 25.19 | 70.8 | 10.926 | 14.66 | 5801.0 | 3 | True |
| 12-13 16:44 | AD2-base-NC13-1024-d1 | 1 | retrieval1 | 483.92 | 35.05 | 100.0 | 10.926 | 15.104 | 67238.1 | 3 | True |
| 12-13 16:45 | AD2-base-NC13-1024-d1 | 1 | retrieval2 | 758.8 | 32.28 | 100.0 | 10.926 | 14.98 | 11693.4 | 3 | True |
| 12-13 16:46 | AD2-base-NC13-1024-d1 | 2 | json1 | 643.55 | 21.99 | 82.6 | 10.926 | 14.708 | 7239.8 | 3 | True |
| 12-13 16:46 | AD2-base-NC13-1024-d1 | 2 | prose1 | 624.46 | 24.32 | 83.4 | 10.926 | 14.508 | 4366.4 | 1 | True |
| 12-13 16:45 | AD2-base-NC13-1024-d1 | 2 | retrieval1 | 734.45 | 11.4 | 100.0 | 10.926 | 14.67 | 22720.7 | 3 | True |
| 12-13 16:46 | AD2-base-NC13-1024-d1 | 2 | retrieval2 | 761.5 | 21.48 | 100.0 | 10.926 | 14.729 | 15236.0 | 3 | True |
| 12-13 16:42 | AD2-base-NC13-1024-d3 | 1 | json1 | 511.21 | 31.85 | 67.9 | 10.929 | 15.072 | 8433.1 | 3 | True |
| 12-13 16:42 | AD2-base-NC13-1024-d3 | 1 | prose1 | 571.17 | 21.03 | 40.4 | 10.929 | 14.954 | 8978.0 | 3 | True |
| 12-13 16:41 | AD2-base-NC13-1024-d3 | 1 | retrieval1 | 487.84 | 25.86 | 64.1 | 10.929 | 15.252 | 63134.1 | 3 | True |
| 12-13 16:41 | AD2-base-NC13-1024-d3 | 1 | retrieval2 | 703.4 | 28.68 | 55.7 | 10.929 | 15.185 | 51558.6 | 3 | True |
| 12-13 16:43 | AD2-base-NC13-1024-d3 | 2 | json1 | 646.56 | 31.4 | 66.4 | 10.929 | 14.617 | 5806.1 | 1 | True |
| 12-13 16:43 | AD2-base-NC13-1024-d3 | 2 | prose1 | 635.4 | 23.03 | 36.4 | 10.929 | 14.668 | 23261.8 | 3 | True |
| 12-13 16:42 | AD2-base-NC13-1024-d3 | 2 | retrieval1 | 752.1 | 34.46 | 59.7 | 10.929 | 14.492 | 25299.6 | 3 | True |
| 12-13 16:42 | AD2-base-NC13-1024-d3 | 2 | retrieval2 | 779.12 | 27.46 | 55.7 | 10.929 | 14.434 | 549.8 | 3 | True |
| 12-13 16:48 | AD2-nommvq-NC13-1024-d3 | 1 | json1 | 545.75 | 24.84 | 51.9 | 10.901 | 14.946 | 9400.1 | 0 | True |
| 12-13 16:48 | AD2-nommvq-NC13-1024-d3 | 1 | prose1 | 619.77 | 24.59 | 66.2 | 10.901 | 14.947 | 16215.4 | 1 | True |
| 12-13 16:48 | AD2-nommvq-NC13-1024-d3 | 1 | retrieval1 | 503.62 | 25.11 | 55.7 | 10.901 | 15.096 | 34596.5 | 3 | True |
| 12-13 16:48 | AD2-nommvq-NC13-1024-d3 | 1 | retrieval2 | 751.09 | 29.46 | 59.7 | 10.901 | 14.821 | 9421.1 | 3 | True |
| 12-13 16:59 | AD2-nommvq-NC13-1024-d3 | 2 | json1 | 366.97 | 0.75 | 59.0 | 10.901 | 15.36 | 43984.1 | 3 | True |
| 12-13 16:49 | AD2-nommvq-NC13-1024-d3 | 2 | retrieval1 | 744.02 | 4.36 | 59.7 | 10.901 | 15.158 | 14379.8 | 3 | True |
| 12-13 16:50 | AD2-nommvq-NC13-1024-d3 | 2 | retrieval2 | 728.21 | 1.02 | 59.7 | 10.901 | 15.145 | 18188.4 | 3 | True |

### ISTA IQ2_S bench @102K (phase4q) (32 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-13 17:29 | ISTA-NC13-1024 | 1 | json1 | 702.88 | 33.34 | 52.6 | 11.29 | 15.06 | 10071.9 | 3 | True |
| 12-13 17:29 | ISTA-NC13-1024 | 1 | prose1 | 705.62 | 24.26 | 71.1 | 11.29 | 15.064 | 5985.5 | 3 | True |
| 12-13 17:28 | ISTA-NC13-1024 | 1 | retrieval1 | 449.75 | 59.04 | 72.9 | 11.29 | 15.013 | 27163.4 | 3 | True |
| 12-13 17:28 | ISTA-NC13-1024 | 1 | retrieval2 | 941.24 | 64.98 | 72.9 | 11.29 | 14.951 | 23955.9 | 3 | True |
| 12-13 17:30 | ISTA-NC13-1024 | 2 | json1 | 823.08 | 30.99 | 94.9 | 11.29 | 14.907 | 3325.5 | 0 | True |
| 12-13 17:30 | ISTA-NC13-1024 | 2 | prose1 | 703.15 | 26.45 | 57.0 | 11.29 | 14.88 | 3726.5 | 3 | True |
| 12-13 17:29 | ISTA-NC13-1024 | 2 | retrieval1 | 826.52 | 13.25 | 72.9 | 11.29 | 14.693 | 3614.2 | 3 | True |
| 12-13 17:29 | ISTA-NC13-1024 | 2 | retrieval2 | 678.88 | 23.99 | 72.9 | 11.29 | 14.818 | 3472.3 | 3 | True |
| 12-13 17:36 | ISTA-NC17-1024 | 1 | json1 | 530.33 | 1.72 | 85.9 | 10.301 | 15.165 | 50549.0 | 3 | True |
| 12-13 17:36 | ISTA-NC17-1024 | 1 | prose1 | 535.33 | 7.68 | 64.9 | 10.301 | 14.238 | 3297.9 | 3 | True |
| 12-13 17:31 | ISTA-NC17-1024 | 1 | retrieval1 | 370.09 | 31.9 | 78.6 | 10.301 | 15.074 | 45647.6 | 3 | True |
| 12-13 17:32 | ISTA-NC17-1024 | 1 | retrieval2 | 574.84 | 28.31 | 72.9 | 10.301 | 14.921 | 11947.1 | 3 | True |
| 12-13 17:38 | ISTA-NC17-1024 | 2 | json1 | 634.53 | 12.62 | 87.3 | 10.301 | 13.643 | 2701.5 | 3 | True |
| 12-13 17:38 | ISTA-NC17-1024 | 2 | prose1 | 446.58 | 22.54 | 69.9 | 10.301 | 13.916 | 1213.1 | 0 | True |
| 12-13 17:37 | ISTA-NC17-1024 | 2 | retrieval1 | 447.63 | 40.76 | 72.9 | 10.301 | 13.682 | 13245.2 | 3 | True |
| 12-13 17:37 | ISTA-NC17-1024 | 2 | retrieval2 | 627.07 | 23.2 | 72.9 | 10.301 | 13.682 | 611.0 | 3 | True |
| 12-13 17:19 | ISTA-NC5-1024 | 1 | json1 | 229.98 | 2.28 | 82.8 | 12.988 | 14.927 | 15454.1 | 3 | True |
| 12-13 17:21 | ISTA-NC5-1024 | 1 | prose1 | 588.42 | 3.92 | 38.8 | 12.988 | 14.478 | 3944.9 | 3 | True |
| 12-13 17:15 | ISTA-NC5-1024 | 1 | retrieval1 | 481.25 | 1.11 | 78.6 | 12.988 | 15.118 | 18055.3 | 3 | True |
| 12-13 17:16 | ISTA-NC5-1024 | 1 | retrieval2 | 460.04 | 0.95 | 78.6 | 12.988 | 15.046 | 6409.8 | 3 | True |
| 12-13 17:22 | ISTA-NC5-1024 | 2 | json1 | 550.67 | 10.06 | 58.7 | 12.988 | 12.94 | 9763.9 | 3 | True |
| 12-13 17:22 | ISTA-NC5-1024 | 2 | prose1 | 1063.12 | 49.92 | 67.8 | 12.988 | 12.893 | 2139.2 | 3 | True |
| 12-13 17:21 | ISTA-NC5-1024 | 2 | retrieval1 | 1079.93 | 57.15 | 78.6 | 12.988 | 13.815 | 9493.4 | 3 | True |
| 12-13 17:22 | ISTA-NC5-1024 | 2 | retrieval2 | 1054.31 | 14.84 | 72.9 | 12.988 | 12.166 | 1036.9 | 3 | True |
| 12-13 17:25 | ISTA-NC9-1024 | 1 | json1 | 275.9 | 7.31 | 93.3 | 12.13 | 15.078 | 24467.3 | 3 | True |
| 12-13 17:26 | ISTA-NC9-1024 | 1 | prose1 | 257.39 | 7.55 | 66.8 | 12.13 | 14.84 | 14110.0 | 3 | True |
| 12-13 17:24 | ISTA-NC9-1024 | 1 | retrieval1 | 692.11 | 46.26 | 78.6 | 12.13 | 15.202 | 37442.5 | 3 | True |
| 12-13 17:24 | ISTA-NC9-1024 | 1 | retrieval2 | 737.02 | 9.99 | 78.6 | 12.13 | 15.035 | 8824.6 | 3 | True |
| 12-13 17:27 | ISTA-NC9-1024 | 2 | json1 | 985.35 | 45.68 | 91.5 | 12.13 | 14.333 | 15653.3 | 3 | True |
| 12-13 17:27 | ISTA-NC9-1024 | 2 | prose1 | 921.63 | 26.48 | 60.3 | 12.13 | 14.875 | 9268.2 | 3 | True |
| 12-13 17:26 | ISTA-NC9-1024 | 2 | retrieval1 | 864.67 | 68.17 | 78.6 | 12.13 | 14.515 | 12976.5 | 3 | True |
| 12-13 17:26 | ISTA-NC9-1024 | 2 | retrieval2 | 1091.9 | 41.75 | 78.6 | 12.13 | 14.065 | 3924.9 | 3 | True |

### ISTA IQ2_S full bench @32K partial-stopped (phase4q) (42 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-13 19:16 | ISTA32-NC0-1024 | 1 | json1 | 1417.06 | 122.36 | 90.4 | 12.809 | 14.746 | 4120.6 | 3 | True |
| 12-13 19:16 | ISTA32-NC0-1024 | 1 | prose1 | 1493.2 | 77.31 | 42.7 | 12.809 | 14.974 | 9692.6 | 3 | True |
| 12-13 19:16 | ISTA32-NC0-1024 | 1 | retrieval1 | 1613.26 | 109.33 | 80.0 | 12.792 | 14.984 | 12052.2 | 2 | True |
| 12-13 19:16 | ISTA32-NC0-1024 | 1 | retrieval2 | 1742.8 | 110.78 | 80.0 | 12.809 | 14.995 | 929.5 | 2 | True |
| 12-13 19:16 | ISTA32-NC0-1024 | 2 | json1 | 1504.34 | 127.02 | 91.0 | 12.809 | 14.904 | 15581.3 | 3 | True |
| 12-13 19:17 | ISTA32-NC0-1024 | 2 | prose1 | 1466.81 | 75.17 | 45.3 | 12.809 | 14.659 | 10693.1 | 3 | True |
| 12-13 19:16 | ISTA32-NC0-1024 | 2 | retrieval1 | 1711.2 | 107.64 | 80.0 | 12.809 | 14.793 | 1822.6 | 2 | True |
| 12-13 19:16 | ISTA32-NC0-1024 | 2 | retrieval2 | 1689.29 | 106.21 | 80.0 | 12.809 | 14.878 | 15581.3 | 2 | True |
| 12-13 19:38 | ISTA32-NC13-1024 | 1 | json1 | 525.22 | 26.91 | 87.3 | 10.16 | 14.872 | 7092.2 | 3 | True |
| 12-13 19:39 | ISTA32-NC13-1024 | 1 | prose1 | 599.53 | 4.06 | 54.4 | 10.16 | 15.194 | 16293.3 | 3 | True |
| 12-13 19:37 | ISTA32-NC13-1024 | 1 | retrieval1 | 502.08 | 14.75 | 77.2 | 10.157 | 15.149 | 42989.6 | 3 | True |
| 12-13 19:37 | ISTA32-NC13-1024 | 1 | retrieval2 | 691.11 | 11.46 | 77.2 | 10.16 | 15.104 | 17369.1 | 3 | True |
| 12-13 19:42 | ISTA32-NC13-1024 | 2 | json1 | 482.97 | 6.23 | 51.8 | 10.16 | 15.027 | 23692.3 | 3 | True |
| 12-13 19:43 | ISTA32-NC13-1024 | 2 | prose1 | 505.23 | 8.06 | 67.8 | 10.16 | 15.151 | 29007.4 | 3 | True |
| 12-13 19:40 | ISTA32-NC13-1024 | 2 | retrieval1 | 725.14 | 1.31 | 77.2 | 10.16 | 15.145 | 5109.4 | 3 | True |
| 12-13 19:41 | ISTA32-NC13-1024 | 2 | retrieval2 | 618.53 | 2.07 | 77.2 | 10.16 | 14.967 | 4284.6 | 3 | True |
| 12-13 19:45 | ISTA32-NC17-1024 | 1 | retrieval1 | 323.99 | 8.53 | 80.0 | 9.227 | 14.974 | 25176.3 | 3 | True |
| 12-13 19:46 | ISTA32-NC17-1024 | 1 | retrieval2 | 371.6 | 10.05 | 80.0 | 9.227 | 14.659 | 7180.4 | 3 | True |
| 12-13 19:18 | ISTA32-NC3-1024 | 1 | json1 | 1011.48 | 52.0 | 75.0 | 12.265 | 14.427 | 6540.8 | 3 | True |
| 12-13 19:18 | ISTA32-NC3-1024 | 1 | prose1 | 1077.31 | 30.1 | 61.8 | 12.265 | 14.639 | 8637.0 | 0 | True |
| 12-13 19:18 | ISTA32-NC3-1024 | 1 | retrieval1 | 1179.67 | 49.03 | 80.0 | 12.265 | 14.85 | 11962.7 | 2 | True |
| 12-13 19:18 | ISTA32-NC3-1024 | 1 | retrieval2 | 1290.19 | 68.24 | 80.0 | 12.265 | 14.669 | 16487.0 | 2 | True |
| 12-13 19:19 | ISTA32-NC3-1024 | 2 | json1 | 1048.65 | 44.71 | 64.1 | 12.265 | 14.878 | 4785.2 | 3 | True |
| 12-13 19:19 | ISTA32-NC3-1024 | 2 | prose1 | 1093.67 | 49.57 | 99.3 | 12.265 | 14.885 | 1357.8 | 0 | True |
| 12-13 19:18 | ISTA32-NC3-1024 | 2 | retrieval1 | 1293.55 | 19.32 | 80.0 | 12.265 | 14.807 | 6372.6 | 2 | True |
| 12-13 19:18 | ISTA32-NC3-1024 | 2 | retrieval2 | 1270.0 | 43.04 | 80.0 | 12.265 | 14.926 | 4191.3 | 2 | True |
| 12-13 19:20 | ISTA32-NC5-1024 | 1 | json1 | 1032.12 | 94.03 | 93.3 | 11.857 | 15.031 | 26858.9 | 3 | True |
| 12-13 19:20 | ISTA32-NC5-1024 | 1 | prose1 | 1134.68 | 78.91 | 69.0 | 11.857 | 14.952 | 3254.0 | 0 | True |
| 12-13 19:20 | ISTA32-NC5-1024 | 1 | retrieval1 | 963.97 | 45.29 | 71.7 | 11.855 | 15.077 | 29500.6 | 3 | True |
| 12-13 19:20 | ISTA32-NC5-1024 | 1 | retrieval2 | 1242.55 | 74.41 | 71.7 | 11.857 | 15.031 | 24615.3 | 3 | True |
| 12-13 19:21 | ISTA32-NC5-1024 | 2 | json1 | 894.59 | 15.55 | 87.8 | 11.857 | 15.048 | 10590.4 | 3 | True |
| 12-13 19:21 | ISTA32-NC5-1024 | 2 | prose1 | 991.64 | 32.14 | 51.8 | 11.857 | 14.839 | 3686.2 | 3 | True |
| 12-13 19:20 | ISTA32-NC5-1024 | 2 | retrieval1 | 1287.95 | 73.79 | 71.7 | 11.857 | 15.169 | 18557.5 | 3 | True |
| 12-13 19:20 | ISTA32-NC5-1024 | 2 | retrieval2 | 1240.51 | 73.05 | 71.7 | 11.857 | 15.188 | 8592.3 | 3 | True |
| 12-13 19:26 | ISTA32-NC9-1024 | 1 | json1 | 646.56 | 2.11 | 88.1 | 11.031 | 15.27 | 31348.8 | 3 | True |
| 12-13 19:30 | ISTA32-NC9-1024 | 1 | prose1 | 308.8 | 1.78 | 39.5 | 11.031 | 15.292 | 22714.5 | 3 | True |
| 12-13 19:22 | ISTA32-NC9-1024 | 1 | retrieval1 | 705.36 | 4.01 | 66.7 | 11.029 | 15.272 | 32228.6 | 3 | True |
| 12-13 19:23 | ISTA32-NC9-1024 | 1 | retrieval2 | 836.49 | 1.63 | 66.7 | 11.031 | 15.226 | 24876.1 | 3 | True |
| 12-13 19:35 | ISTA32-NC9-1024 | 2 | json1 | 627.81 | 1.44 | 46.5 | 11.031 | 15.051 | 8895.2 | 0 | True |
| 12-13 19:36 | ISTA32-NC9-1024 | 2 | prose1 | 748.72 | 15.36 | 69.9 | 11.031 | 15.018 | 50604.2 | 0 | True |
| 12-13 19:31 | ISTA32-NC9-1024 | 2 | retrieval1 | 857.39 | 9.79 | 66.7 | 11.031 | 14.642 | 6457.5 | 3 | True |
| 12-13 19:31 | ISTA32-NC9-1024 | 2 | retrieval2 | 881.36 | 35.37 | 66.7 | 11.031 | 14.321 | 10037.1 | 3 | True |

### ISTA needle gate @102K NC9 (phase4q) (2 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-13 18:06 | ISTA-NC9-1024-NEEDLE | 1 | retrieval1 | 447.28 | 56.25 | 88.2 | 12.491 | 14.905 | 31530.5 | 3 | True |
| 12-13 18:09 | ISTA-NC9-1024-NEEDLE | 2 | retrieval2 | 546.95 | 15.11 | 88.2 | 12.493 | 14.199 | 20368.5 | 3 | True |

### ISTA needle gate @256K NC9 (phase4q) (2 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-13 18:46 | ISTA-NC9-1024-NEEDLE256K | 1 | retrieval1 | 141.38 | 4.69 | 71.7 | 14.177 | 15.186 | 43113.1 | 3 | True |
| 12-13 19:01 | ISTA-NC9-1024-NEEDLE256K | 2 | retrieval2 | 292.12 | 22.1 | 71.7 | 14.055 | 15.118 | 24834.3 | 3 | True |

### Server A/B shifts (abshift) (9 rows)

| ts | config | pass | cell | pp | tg | acc% | peakP | peakRAM | pages/s | needle | ok |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-12 13:55 | pp256nc28-ctl | 1 | long | 467.1284609634689 | 28.358150505588867 | None | 11.16 | None | None | None | True |
| 12-12 13:55 | pp256nc28-ctl | 1 | needle | 104.29 | 24.29 | None | None | None | None | 3 | True |
| 12-12 13:55 | pp256nc28-ctl | 1 | short | 416.2419460682062 | 26.312619572014004 | None | 11.16 | None | None | None | True |
| 12-12 13:59 | pp256nc28-par | 1 | long | 479.2494357224386 | 28.04938266050433 | None | 11.16 | None | None | None | True |
| 12-12 13:59 | pp256nc28-par | 1 | needle | 114.86 | 22.93 | None | None | None | None | 3 | True |
| 12-12 13:59 | pp256nc28-par | 1 | short | 470.332611273409 | 25.35110645477388 | None | 11.16 | None | None | None | True |
| 12-12 13:48 | pp256u512-par | 1 | long | 515.2769912318632 | 28.440960628729133 | None | 12.07 | None | None | None | True |
| 12-12 13:48 | pp256u512-par | 1 | needle | 116.28 | 27.09 | None | None | None | None | 3 | True |
| 12-12 13:48 | pp256u512-par | 1 | short | 503.96035908721126 | 25.55489763465665 | None | 12.07 | None | None | None | True |

Total rows in appendix: 787

