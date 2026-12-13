# CPU Kernel Breakdown (Phase 3 instrumentation)

Instrumentation: timers in `ggml_compute_forward_mul_mat` /
`ggml_compute_forward_mul_mat_id` (ggml-cpu.c, branch phase1a-perf, +73/-2 lines
vs b13016). Per-thread buffered accumulators, CSV at exit; periodic dump every
131k calls + signal handler. Overhead: bench tg 35.07 instrumented = 35.07
unpatched baseline median → **0.0%**.

Graph reality (verified in source):
- Dense tensors (attention/SSM/shared/lm_head) run on Vulkan. CPU backend sees
  ONLY expert ops from layers 0..20 (nc21): `mul_mat_id` classes 9/10/11/13/17.
  No `mul_mat` classes fired in bench or server runs.
- Expert tensor types (GGUF ids, file-offset verified): gate/up = IQ4_XS
  (blk0-7, type 23, 136 B/blk), Q4_K (blk8-20, type 12, 144 B/blk);
  down = Q5_K (type 13, 176 B/blk) on CPU layers. Q6_K exists only on GPU layers.
- All vecdot kernels (iq4_xs:4133, q4_K:2167, q5_K:2345, q6_K:2555 in
  arch/x86/quants.c) are `#if defined __AVX2__` widest — **no AVX-512 variants**.
- Tiled kernels need rows>=8 per expert; batch-4 verification never qualifies.

## Bench mode (ncols=1, 768 tg tokens, thread0 = critical path)

| class | ms/pass | share of MMID | calls/thread |
|---|---|---|---|
| MMID loop down Q5_K | 3.075 | 38.2% | 16149 |
| MMID loop gate/up IQ4_XS+Q4_K | 4.837 | 60.0% | 32298 |
| MMID quantize activations | 0.056 | 0.7% | 48447 |
| MMID rowmap + barrier | 0.093 | 1.2% | 48447 |
| MMID scale | 0.002 | 0.0% | 48447 |
| **Total MMID** | **8.06** | 100% | |

Pass total 28.51 ms → MMID loops = 28.3% of pass. Per-op averages (thread-summed):
down 1.17 µs/thread-call... (sum 18897.6ms/16149 calls/8thr ≈ 146 µs per thread-op).
Effective streaming rates: down 121.1 MB/pass ÷ 3.075 ms = **39.4 GB/s**;
gate/up 194.0 MB ÷ 4.837 ms = **40.1 GB/s** → both at single-channel DRAM practical peak.

## Server mode (batch-4 verification, 130 captured forwards, thread0)

| class | ms/pass | share of MMID | calls/thread |
|---|---|---|---|
| MMID loop down Q5_K | 16.756 | 42.0% | 2730 |
| MMID loop gate/up IQ4_XS+Q4_K | 22.739 | 57.0% | 5462 |
| MMID quantize + rowmap/barrier + scale | 0.397 | 1.0% | 8192 |
| **Total MMID** | **39.89** | 100% | |

Long-run pass 55.8 ms (synthetic prompt, 100% draft acceptance, tg 71.9) →
MMID loops = 71.5% of pass. Per-column cost vs ncols=1: down ×5.45 total
(×1.36/column), gate/up ×4.70 (×1.17/column) — cache pressure across columns,
but DRAM-once equivalent only 7.2/8.5 GB/s → compute/cache-bound regime.

## What is NOT in these numbers

- Repack.cpp extra path (prefill always; ~18% of server decode forwards):
  bypasses ggml-cpu.c mul_mat_id, uninstrumented.
- Elementwise expert ops (silu_mul, add_id), engram get_rows, norms on CPU:
  inside the pass residual (bench ~20.4 ms, server ~15.9 ms incl. GPU+sync).
- Weight dequantization is fused inside vecdot; no separate dequant timer exists
  in stock code. At ncols=1 its cost hides under memory waits (39–40 GB/s achieved);
  at ncols=4 it is part of the compute-bound loop time above.
