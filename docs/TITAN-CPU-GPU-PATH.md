# TITAN CPU/RAM/GPU path — byte-budget work plan

Goal: speed the process by connecting CPU + RAM + GPU to the model with **zero wasted bytes**.
Every lever below is gated by measured 32K evidence (N=3 medians). Locked refs:
Q8BASE (nc21 q8_0 ub512 d3 -bs): mean-tg **62.20**, r2pp **308.55**, peakP **13.70 GiB**.

## Byte ledger (from read-only audit, Dec 11)

| tier | capacity | bandwidth | role per pass (nc21) |
|---|---|---|---|
| VRAM (RX 7800 XT) | 17,179,869,184 B (16 GiB), ~15.1 GiB usable | 624 GB/s peak | dense 2,549,771,776 B + GPU experts 315,627,360 B + KV ~356 MB @32K q8 ≈ 3.23 GB → ~8 ms |
| RAM (1×16 GB DDR5-6000, **single channel**) | 16,519,049,216 B (15.385 GiB) | 48 GB/s theor., ~38 eff. | CPU experts 331,408,728 B/pass read + dequant compute ~1.05 GFLOP → **26–42 ms (bottleneck)** |
| CPU caches | L1 32+32 KiB/core, L2 8,388,608 B, L3 16,777,216 B | — | dequant buffers/activations only; expert working set (647 MB/pass) ≫ L3 |
| NVMe (Samsung 1 TB) | C: free 76.3 GiB | ~1.2 GB/s eff. in fault path | pagecache misses only: NC21 102 KiB/token; cliff at 2.4–2.7 MB/token |
| Engram table | 11,520,258,048 B, 160,003,584 rows × 72 B | RAM/NVMe random | few rows/token, but each touches a fresh 4 KiB page |

Model: 35,184,587,040 B file. Experts 20,703,084,544 B (41×256, topk 8, 1,972,474 B avg/expert).
Per-pass active bytes ≈ 3.32 GiB (NC21 @32K q8). Measured pass ≈ 50–57 ms; GPU ≈ 8 ms.

## Stage A — OS process path (DONE: no-promote, Dec 11)

Probe (same-position cells, affinity 0x5555 verified applied):
CTL r2 pp195.8/tg59.4, json1 tg53.6 · PIN 191.4/58.2, 52.5 · PINPRIO 192.9/59.2,
49.5 · PINPRIOWS 192.6/58.4, 46.2 (WS-lock syscall failed: needs privilege).
Untuned ≈ tuned → full N=3 cancelled by operator (54 cells never ran).
Code stays in engine.py default-OFF (harmless, may revisit with source build).

Post-spawn tuning in `titan_layer/engine.py` (`_apply_proc_tuning`, default OFF):
- `pin_physical_cores`: affinity mask 0x5555 (verified: logicals 0,2,…,14, one per
  physical core; SMT siblings excluded) — kills thread-pairing losses.
- `proc_priority=above_normal`: SetPriorityClass.
- `lock_working_set_gib`: SetProcessWorkingSetSizeEx min WS (protects mmap pages
  from trimming; risky on saturated RAM — opt-in experiment).
Harness: `scripts/proc_tuning_ab.py` (variants PIN / PINPRIO / PINPRIOWS; probe
pass99 first, then N=3). Promotion gate: mean-tg > 62.20 AND r2pp ≥ 308.55 AND
peakP ≤ 14.50. Power plan already Ultimate Performance (scanned) — no gain there.

## Stage B — llama.cpp flags not yet swept at 32K q8

- `--mlock` / load_mode `mmap+mlock`: lock CPU-tensor pages in RAM. Byte risk:
  CPU experts 9.9 GiB + engram 10.7 GiB > 15.385 GiB RAM → partial lock/swap.
- `--no-mmap`: allocates CPU tensors explicitly (20.6 GiB > RAM — predicted fail).
- threads 7/9×tb variants: frequency/SMT residuals after affinity pinning.

## Stage C — source build of llama.cpp b13016

Toolchain scanned: cmake + ninja present (pip), git present, `cl` not in PATH
(check VS via vswhere). Vendor ships per-arch ggml-cpu DLLs (…cannonlake etc.);
a native AVX-512 Zen4 build + LTO may win a few % on CPU dequant. Build-only
comparison first (same flags), no patches.

## Stage D — custom CPU/GPU path (Phase 3, gated)

Only if A–C evidence shows kernel/graph-bound time worth >10%:
- fused Q4_K dequant+matvec for CPU experts (Zen 4 AVX-512),
- overlap CPU-expert nodes with GPU dense nodes (kill graph-split sync),
- hot-expert VRAM slot-pool cache (Strata-style; llama.cpp's --moe-cache-mib
  measured tg ~15 — rejected, do not retry as-is),
- engram prefetch of next-token rows during current-layer compute.

## Non-goals / already rejected (measured)

- More GPU experts (nc≤19): VRAM-spill cliff, pp 88–211 / tg 31–55.
- More CPU layers (nc≥23): more CPU dequant bytes/pass — ladder confirming.
- Batching, moe-cache: measured worse. ub1024: prefill only, tg-negative at 32K.

## Honest ceiling (from byte math)

CPU tier ≈ 70% of pass time. 100 tg needs pass ≤ ~35 ms (−35–40%). OS tuning
(Stage A) can only reclaim sync/scheduling waste (est. 0–8%). The remaining
gap needs fewer CPU-expert bytes (lighter quant — quality decision) or custom
kernels (Stage D). No config lever left moves tg by >10%.
