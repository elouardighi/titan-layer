# Memory Bottlenecks (Phase 6)

## Measured

- **ncols=1 expert loops are DRAM-bandwidth-bound (proven):** down Q5_K streams
  121.1 MB/pass in 3.075 ms = **39.4 GB/s**; gate/up streams 194.0 MB in 4.837 ms =
  **40.1 GB/s**. Single-channel DDR5-6000 theoretical = 48 GB/s; practical stream
  peak ≈ 40 GB/s. Both loops sit AT the practical peak → memory-bound, not
  instruction-bound, at batch 1.
- **ncols=4 (server):** same weight bytes, loops 16.76/22.74 ms → DRAM-once
  equivalent 7.2/8.5 GB/s (×4-stream equivalent 28.9/34.1 GB/s). Not DRAM-saturated:
  compute + cache behavior dominates. Per-column cost rises +36% (down) / +17%
  (gate/up) vs ncols=1 — weight rows re-read per column exceed L2 (1 MiB/core)
  working sets in chunking order, some L3 (16 MiB) / DRAM re-reads.
- **RAM saturation (structural):** process peak RAM ≈ 15.3 GiB of 15.385 GiB total
  (sampling: ram_used median 15.3 GiB post-load). Standby cache ≈ 66 MiB.
  CPU experts (9.9 GiB @nc21) + engram hot pages cannot co-reside.
- **Page faults:** decode-window median 7,327 pages/s ≈ 29 MB/s from NVMe
  (sampling last-35% window; includes pp segment). Load phase: millions/s
  (model mmap fault-in, expected). Historical per-token: NC21 ~102 KiB/token
  (json cells) vs NC19/17 2.4–2.7 MB/token (spill cliff).
- **VRAM:** dedicated 13.4–13.7 GiB during bench (gate 14.5 GiB proc — respected;
  proc-attributed counter reads 12.2–12.5 GiB, attribution differs by counter).

## Not measurable here (stated, not invented)

- L1/L2/L3 miss rates, stall cycles: need VTune or admin ETW hardware counters.
  Unavailable in this shell; bandwidth verdicts above use measured bytes/time.
- Hard vs soft faults split: PDH "Pages Input/sec" counts hard faults (disk reads);
  soft-fault rate not captured. Engram random-row lookups contribute to hard faults
  when pages are evicted (10.73 GiB table vs ~0 standby).
- NUMA: single node (desktop), N/A.

## Conclusions

1. **Batch-1 is DRAM-bound** — only more bandwidth (dual-channel RAM: theoretical
   96 GB/s, practical ~78–80) or fewer bytes ( lighter quant / slot pool) helps.
   EST dual-channel effect on bench: loops 8.06→~4.3 ms, tg 35.07→~41.
2. **Batch-4 (production) is compute/cache-bound** — AVX-512 vecdot + better
   column-blocking (keep weight row in L2 across the 4 columns) are the levers;
   DRAM is not saturated (7–9 GB/s once-equivalent).
3. RAM capacity is the structural constraint behind every cliff observed
   (nc≤19 spill, nc25 fault growth, F16 KV pressure). 32 GB dual-channel
   downgrades all three cliffs materially (EST, untested — hardware change).
