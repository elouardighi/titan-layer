# Phase 7 — the 28.5 ms vs 53–55 ms discrepancy

## Measurements

- **llama-bench TG256** (built b13016, nc21 q8_0, -t 8, no spec decoding):
  35.16 tok/s → **28.45 ms per token**, and per token = per target pass (batch 1).
  Path: `ggml_compute_forward_mul_mat` → tiled rejected (rows=1 < 8) →
  activation quantize to Q8_K → vec_dot chunk loop. No draft generation,
  no sampling beyond bench argmax, KV grows 2048→2304.
- **Server Q8BASE** (engine32.jsonl, 18 ok rows, draft-mtp d3 ungated):
  draft_n/draft_accepted are **request totals**. Assuming full 3-token drafts
  (draft_n divisible by 3 in all medians: 330, 329*, 402, 414 — *329 = 109×3+2,
  last pass partial), passes ≈ draft_n/3, tok/pass = output_tokens/passes:

  | cell | tok/pass | tg med | implied pass ms |
  |---|---|---|---|
  | retrieval2 | 3.62 | 66.4 | 54.5 |
  | json1 | 3.64 | 66.5 | 53.9 |
  | json2 | 3.65 | 68.3 | 53.4 |
  | prose1 | 2.99 | 55.6 | 53.6 |
  | prose2 | 2.90 | 54.1 | 53.4 |

  Pass time is **constant 53.4–54.5 ms regardless of acceptance/workload** —
  i.e. governed by batch-4 verification execution, not by how many tokens accept.

## Explanation (hypothesis H1, to be confirmed by Phase 3 instrumentation)

Server pass = batch of 4 tokens (1 + 3 draft) through mul_mat / mul_mat_id.
Tiled path requires rows ≥ 8 (`ggml_tiled_min_batch`, tiled.cpp:1202) → not taken;
experts go through the vec_dot loop once per column (4 columns), with weight rows
re-read per column (gate row ≈45 KiB fits L2, so columns 2–4 mostly hit L2/L3).

Model CPU expert time as C(n) = M + K·n (M = weight streaming paid once per pass,
K = per-column compute). With GPU+sync+overhead G ≈ 8 ms (audit estimate, both paths):
- bench: G + M + K = 28.5 → M + K ≈ 20.5
- server: G + M + 4K ≈ 53.9 → M + 4K ≈ 45.9
- → K ≈ 8.5 ms, M ≈ 12.0 ms. Marginal column costs 41% of the first column.

Interpretation if H1 holds: single-token CPU expert time is ~58% memory-streaming
(M) and ~42% compute-scaling (K). An AVX-512 vecdot widening attacks K (and any
instruction-throughput part of M): perfect 2× on K → bench pass 28.5→24.3 ms
(tg 35.2→41.2), server pass 53.9→45.4 ms (tg 62.2→~74, EST). M needs bandwidth /
locality work (slot pool, row scheduling for L2 reuse, dual-channel RAM), not wider ALU.

## Caveats

- G equality is assumed; GPU batch-4 matmul and MTP draft compute differ from bench.
  Server also pays sampling (backend), scheduler and sync overheads absent in bench.
- passes ≈ draft_n/3 assumes full drafts; if some passes drafted <3, true passes are
  higher and implied pass ms lower (bounded: prose draft totals 402/414 are ≥3×134/138).
- Instrumentation (perf classes: mul_mat_id loop split by tokens≤8/>8, mul_mat loop
  ncols=1/>1) measures C1 vs C4 directly and replaces this algebra with evidence.
