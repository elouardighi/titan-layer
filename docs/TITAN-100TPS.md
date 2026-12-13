# TITAN ENGINE — road to 100+ tok/s (honest plan, measured gates)

Goal stated by operator: **100+ tg tok/s** on this PC (RX 7800 XT 16 GB,
8700F, 16 GB RAM), Qwen4-35B-A3B UD-Q4_K_M, without silently reducing quality.

## Physics ceiling (why this is hard, and what "100+" can honestly mean)

Decode streams the active weights per token. Qwen4-35B-A3B activates
~3B params/token (8 experts/layer × 41 layers). At Q4_K_M (~0.55–0.65 bytes/
effective param blended across experts/router/attention/SSM/MTP), one token
touches roughly **1.7–2.0 GB** of weights. At 624 GB/s GDDR6 the *ideal*
single-stream ceiling is ~310–365 tok/s if everything were VRAM-resident —
but only 13.8 of 16 GiB is usable, 21–22 expert layers live on CPU, and each
CPU-expert token pays PCIe/NVMe page traffic. Real measured single-stream:
**61.9 mean tg @102K (CAND4)**, **62.2 mean tg @32K (Q8BASE)**.

So 100+ single-stream requires removing ~40% of per-token work/bytes — via
levers below, each gated. Aggregate (batched) 100+ is trivially reachable
but was **measured worse** (22–26 tok/s total at conc 8/16) — not a path here.

## Levers, ranked by evidence

| # | lever | expected | status |
|---|---|---|---|
| 1 | **Expert placement @32K q8_0** (ncmoe ladder 25→17) | tg +10–30% if PCIe drops | PROBE DONE: NC19 pp211/tg55, NC17 pp88/tg31 — VRAM-spill cliff (0.47 GiB/layer; RAM 98%, 54–58k pages/s). Full runs trimmed to NC25/23/21; NC19/17 rejected without full N=3 |
| 2 | **Draft-path tuning** (`--spec-draft-n-ubatch`, `--poll`, p-split) | ±3% | Phase 1 done: no-promote (56.3 best vs 62.2 gate) |
| 3 | **MTP depth/gating per workload** (d2/d3/d4 × p_min) | tg +10–90% acceptance-bound | partially measured; d4 gated json tg 40.9 @51K was *worse*; ungated d3 best overall |
| 4 | **ub1024** (prefill only) | pp +65%, tg ~neutral | banked; not a tg lever |
| 5 | **Expert hot-cache** (`--moe-cache-mib`) | tg collapsed to ~15 | **rejected** (measured) |
| 6 | **Batching** (`--parallel`) | agg **worse** (22–26 total) | **rejected** (measured) |
| 7 | **Custom fused kernels** (dequant+MoE gather, RDNA3 waves) | +5–20% *if* profile shows kernel-bound time | Phase 3, gated — needs a profiler first |
| 8 | **Lighter quant** (IQ4_XS / Q2_K_XL-class, Strata-style) | bytes/token ↓30–50% → tg ↑30–50% possible | **quality trade — needs user decision + quality gate**, not silent |

## Execution order (this session)

1. **32K ncmoe ladder @ q8_0** (21 → 17 → 13 → 9): find where tg peaks before
   VRAM/page pressure turns it. VRAM cap ≤14.5 GiB proc; full warm; N=3×6 cells.
2. If tg ≥ 70 @32K: try **d4 ungated** and **p_min 0.5** on the winner.
3. If tg ≥ 85 @32K: stack with **ncmoe 9 + ub512** (ub1024 costs tg at 32K per
   Q8UB1024 58.5 < Q8BASE 62.2 — keep ub512 for tg).
4. Re-validate any winner @102K (CAND4 shape) before any default change.
5. If 32K still plateaus ~65–75: the honest 100+ paths left are
   (a) lighter quant with a quality gate you approve, or
   (b) custom kernels — scoped by a real profile, not hope.

## Gates (no exceptions)

- 3 passes × 6 cells, full warm, medians + min/max reported.
- Promote only if median tg beats the tier baseline with zero pp/VRAM
  regression and needle 3/3 + valid JSON.
- 102K CAND4 default is untouched until a 32K winner re-validates @102K.
