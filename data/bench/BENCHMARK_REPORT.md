# TITAN LAYER — Qwen4-35B-A3B complete benchmark report

- Generated: 2026-12-13 19:49:09
- Sources: main matrix + all sidecar suites (engine32, verify, f16, titan_engine, ncmoe ladder, proc tuning, 256K probes, IQ2/IQ3 benches)
- VRAM cap: 14.5 GiB proc (15.20 dedicated gate) | RAM: 15.385 GiB total (1×16 GB DDR5-6000 single-channel)

## Current records (needle-gated unless flagged)

| ctx | best tg | best pp | config | needle |
|---|---|---|---|---|
| 32,768 | **62.2** | 524.6 (Q8UB1024) | Q8BASE q8_0 nc21 ub512 d3 -bs (UD-Q4_K_M) | 3/3 |
| 51,200 | 56.4 | ~490 (ub1024) | q4_0 d3 nc21 (main matrix) | 3/3 |
| 102,400 | **61.9** | 294.3 | CAND4 q4_0 nc22 ub512 d3 -bs (UD-Q4_K_M) | 3/3 |
| 102,400 | ~74-78 ⚠️ | **1300.2** ⚠️ | IQ2-NC5-1024 (AtomicChat AD-IQ2_XS) — needle FAILS most configs, quality-flagged | 0/3 most |
| 256,000 | 31.6 | **418.0** | B1 ub1024 nc26 MTP-off q4_0 (UD-Q4_K_M) | 3/3 |

⚠️ IQ2_XS speed records are real but retrieval quality is broken/marginal (needle 0/3 on most configs; only NC13/NC17-1024 passed). Do not promote without reading the IQ2 section below.


## Main matrix (Dec 8-9, 67 rows, trend level) (67 rows)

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

## Verify CAND1/CAND2 (N=3) (54 rows)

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

## TITAN ENGINE Phase 1 (draft-path @32K) (72 rows)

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

## IQ3_S bench @102K (phase3k) (70 rows)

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

## Totals

- Measured rows across all suites: **787** (raw JSONL in data/bench/ + phase1a/2k/3k results/)

## Byte audit (summary — details in docs/BRIEF-FOR-AI.md)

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

