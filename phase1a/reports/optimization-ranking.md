# Optimization Ranking (Phase 8 — evidence-ranked, no implementation yet)

## 1. AVX-512 vecdot for CPU experts — PROCEED (first)

- Bottleneck: server CB loops 39.9 ms/pass = 71% of pass; all three kernels
  (IQ4_XS quants.c:4133, Q4_K:2167, Q5_K:2345) are AVX2-only. Batch-4 path is
  compute/cache-bound (DRAM-once 7–9 GB/s), i.e. ALU-addressable.
- Evidence: cpu-kernel-breakdown.md (0.0% instrumentation overhead, clean A/B).
- Max theoretical (EST): 2× loop compute → save ~16 ms/pass → production
  62.2 → ~80–84 tg; synthetic 72 → ~95. Bench tg gains ~0–5% (bandwidth wall).
- Complexity: medium. 512-bit widening of 3 kernels + VNNI dpbusd variant
  (needs __AVX512VNNI__ enablement: MSVC /arch:AVX512 doesn't define it —
  arch_probe.txt; silicon ECX bits suggest VNNI present, runtime guard required).
- Risks: Zen4 AVX-512 is double-pumped (256-bit datapath ×2) — real gain likely
  1.3–1.7×, not 2×. Must validate server-mode (batch-4), not llama-bench.
- Validation: stock-vs-custom server A/B at Q8BASE shape, N=3, needle 3/3.

## 2. CPU/GPU graph overlap — INVESTIGATE SECOND

- Bottleneck: residual ~15.9 ms/pass (GPU+sync+MTP); GPU util 43% in decode
  window; layer-group splits serialize CPU experts vs GPU dense (source-verified).
- Max theoretical (EST): hide ~half the residual → pass −4–8 ms (+8–15% tg).
- Complexity: high (scheduler/graph-split surgery in ggml-backend + llama-graph).
- Risks: synchronization bugs, ordering hazards. Do after kernels (independent).

## 3. Dual-channel RAM 32 GB (hardware, parallel)

- Bottleneck: bench path DRAM-bound at 39–40 GB/s (single channel 48 theor.);
  RAM saturation 15.3/15.385 GiB drives fault cliffs at nc≠21 and F16 KV pressure.
- EST: bench loops halve (tg +~17%); server pass −5–7 ms; cliffs soften.
- Complexity: purchase + install (check motherboard DIMM layout; 8700F supports
  dual-channel DDR5). Does not fix compute-bound batch-4 loops.

## 4. Expert slot pool (Vulkan hot-expert cache) — PHASE 3 CANDIDATE

- Bottleneck it addresses: CPU expert bytes/compute (71% of pass) by moving hot
  experts to VRAM. Headroom exists at nc25 (peakP 11.88 GiB → ~2.5 GiB cache under
  14.5 GiB cap ≈ 5,300 gate/up/down expert triples... ~1,300 full experts).
- Evidence against naive version: stock --moe-cache-mib measured tg 15.7
  (graph fragmentation). A slot-pool must remap ids in ONE graph (Strata-style).
- Complexity: high. Only after kernel win is quantified (Phase 1B first).

## 5. Engram prefetch/locality

- Bottleneck: random 72 B row lookups across 10.73 GiB table; decode-window faults
  ~29 MB/s median (sampling). GLUE between CPU layers — part of residual, unmeasured
  separately (get_rows not instrumented in v1). Prefetch next token's rows during
  current compute is cheap to try later; expected gain small (faults already ~102 KiB/tok at nc21).

## Explicitly rejected by evidence

- Config flags (all swept): ub1024 (tg-negative), draft-path knobs (±3%),
  threads 16 (−7%), affinity (neutral), moe-cache stock (collapse), batching (22–26 agg).
- AVX-512 for bench TG256 expectations: bandwidth wall caps gain ~0–5%.

## Recommended sequence

Phase 1B: AVX-512 vecdot (IQ4_XS + Q4_K first — 57–60% of loop time), server-mode
A/B vs stock, per-kernel timing from the same instrumentation. Then overlap
investigation. Slot pool only if kernel ceiling < target.
