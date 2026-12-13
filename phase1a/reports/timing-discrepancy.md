# Timing Discrepancy: 28.5 ms (bench) vs ~54 ms (server pass) — RESOLVED

## The two measurements

| | llama-bench TG256 | server Q8BASE (historical) |
|---|---|---|
| tok/s | 35.07 (median, 5× -r3) | 62.2 mean-tg |
| batch per graph compute | 1 token (ncols=1) | 4 tokens (1 + 3 draft, verification) |
| draft/sampling | none | draft-mtp d3 + backend sampling |
| path | mul_mat_id vec_dot ×1 column | mul_mat_id vec_dot ×4 columns |
| implied pass time | **28.51 ms** | **53.4–54.5 ms** (all cells, from draft totals) |

Server pass derivation (engine32.jsonl Q8BASE, 18 rows): draft_n/draft_accepted are
request totals. passes ≈ draft_n/3 (full drafts; totals divisible by 3 in medians),
tok/pass = output/passes: retrieval 3.62, json 3.64, prose 2.9–3.0.
pass_ms = tok/pass ÷ tg × 1000 = **53.4–54.5 ms, constant across cells** —
pass time is governed by batch-4 execution, independent of acceptance.

## Measured decomposition (Phase 1A instrumentation, thread0 critical path)

| component | bench (ncols=1) | server (ncols=4) |
|---|---|---|
| CPU MMID loops (down+gate/up) | 8.06 ms | 39.89 ms |
| CPU quantize/barrier/scale | 0.15 ms | 0.40 ms |
| Residual (GPU + sync + MTP + uninstrumented CPU ops) | ~20.3 ms | ~15.9 ms |
| **Pass total** | **28.51 ms** | **55.8 ms** (synthetic long) / 53.9 (hist.) |

CPU loop scaling ncols 1→4: ×4.95 total (down ×5.45, gate/up ×4.70) —
superlinear vs columns due to weight-row re-reads across columns
(per-column +36% down, +17% gate/up). At ncols=1 loops run at DRAM peak
(39–40 GB/s); at ncols=4 they are compute/cache-bound (7–9 GB/s DRAM-once equiv).

## Verdict

The discrepancy is **batch size**, not model/settings/error: a server "pass"
verifies 4 tokens (work ≈ 4× single-token CPU loops, sublinear in bytes due to
cache reuse), then emits 1+accepted tokens. 28.5 ms × (batch effect) ≈ 54 ms
with the measured loop split accounting for the difference (8.06→39.89 ms CPU
loops explain +31.8 of the +25.4–27.3 ms gap; residual shrinks because bench
residual includes proportionally more GPU-bound/idle segments at ncols=1).
Both numbers are correct measurements of different execution paths.
Consequence: **llama-bench TG256 cannot validate server-mode kernel wins** —
Phase 1B A/B must use server-mode batch-4 runs (or bench with ncols=4 batch).
