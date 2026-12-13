# BRIEF FOR AI — TITAN LAYER optimization problem (complete, byte-exact)

_Hand this file to an AI and ask it for a solution. Everything below is measured on the
actual machine. No number is guessed; estimates are labeled EST._

## 1. The question

We run **Qwen4-35B-A3B UD-Q4_K_M** (MoE, 35B total / 3B active) locally via a custom
wrapper around llama.cpp. Best measured single-stream decode: **62.2 tok/s @32K,
61.9 tok/s mean @102K**. Target: **100+ tok/s single-stream** without silently
degrading output quality. All config-level levers are exhausted (see §7–8).
We need: where can per-token bytes/compute still be cut on THIS hardware, or what
custom engine/kernel work (CPU dequant, GPU/CPU overlap, hot-expert caching,
engram handling) would actually move the needle, with byte-level justification?

## 2. The PC (exact, scanned)

| part | spec |
|---|---|
| CPU | AMD Ryzen 7 8700F (Zen 4), 8 physical cores / 16 threads, 4.1 GHz base. L1 32+32 KiB/core, **L2 8,388,608 B total, L3 16,777,216 B (16 MiB)** |
| RAM | **1× 16 GB DDR5-6000 — SINGLE channel.** 16,519,049,216 B total (15.385 GiB usable). Theoretical 48.0 GB/s, effective ~38 GB/s (EST) |
| GPU | AMD Radeon RX 7800 XT, **17,179,869,184 B (16 GiB) GDDR6**, 256-bit @19.5 Gb/s = **624 GB/s** peak. Windows WDDM reserve leaves ~15.1 GiB usable (measured dedicated peaks 15.09–15.14 GiB) |
| NVMe | Samsung MZVMX1T0HCLD-00BH1, 953.9 GiB; C: 899.7 GiB, **free 76.3 GiB**. Effective fault-path read ~1.2 GB/s |
| OS | Windows 11, power plan = Ultimate Performance |
| Toolchain | cmake + ninja (pip) present, git present, MSVC `cl` NOT in PATH (VS presence unverified) |

## 3. The model (exact GGUF inventory)

Split GGUF: shard1 23,664,328,800 B + shard2 11,520,258,240 B = **35,184,587,040 B**.
Tensor payload total 35,173,580,288 B (912 tensors). Metadata: 41 blocks, embd 2048,
**256 experts/layer, top-8 active**, hybrid SSM (30 layers) + full attention every 4th
layer (10 layers, 2 KV heads × 256+256), context_length 1,048,576.

| group | bytes | GiB |
|---|---|---|
| Experts (41 layers × 256; avg 1,972,474 B/expert; ~0.47 GiB/layer) | 20,703,084,544 | 19.28 |
| Engram / per-layer token embd (160,003,584 rows × 72 B, q4_0) | 11,520,258,048 | 10.73 |
| SSM | 1,077,680,640 | 1.00 |
| Shared (lm_head `output.weight` 540,344,320 + token_embd 349,634,560) | 889,978,880 | 0.83 |
| Attention | 706,818,048 | 0.66 |
| Shared experts / routers / MTP head / norms | 227,819,264 | 0.21 |

KV cache bytes/token (10 full-attn layers): q4_0 5,760 B · q8_0 10,880 B · f16 20,480 B.
@102,400 tokens: 0.55 / 1.06 / 1.95 GiB. @256,000: 1.38 / 2.60 / 4.88 GiB.

## 4. Software stack + promoted default (CAND4)

llama.cpp **b13016 Vulkan** (vendor prebuilt, multiple ggml-cpu-* DLLs), driven by
TITAN LAYER (Python wrapper: gateway :1234, llama-server :1235, phone Remote :8787).
Promoted default flags (102,400 ctx, measured pp 294.3 / mean-tg 61.9 / proc VRAM 13.83 GiB, needle 3/3):

```
llama-server -c 102400 -ctk q4_0 -ctv q4_0 -fa on -np 1 -ncmoe 22 -ngl 99
  --spec-type draft-mtp --spec-draft-n-max 3 --backend-sampling
  -b 2048 -ub 512 -t 8 --threads-batch 8 --lazy-mode on --cache-ram 0
  -ot ".*per_layer_token_embd.*=CPU"
```

Methodology for every suite: full expert warming before measuring; 3 passes × 6 cells
(retrieval1/2 = 8K prompt/64 out @t0; json1/2 + prose1/2 = 2K/400 @t0.6); medians +
min/max; needle-in-haystack codes must be 3/3; promotion gates below.

## 5. Tests done — all of them (520 rows on disk, `data/bench/`)

`meanTg` = average of per-cell tg medians (retrieval2, json1/2, prose1/2). `peakP` = max process VRAM GiB.

**Main matrix** (`benchmark_runs.jsonl`, 67 rows, 1–5 rows/cell-group — trend level):
MTP off ≈ 32–34 tg at all ctx (32K/51K/102K). MTP d2 ≈ 45–52, d3 ≈ 45–55 (json best).
256K q4_0 nc22 off: tg 28.9, pp 229.1, needle 3/3, 14.16 GiB. 1,048,576 ctx: load failed.

**verify3 + verify34** (102K=q4_0; CAND search, N=3):
BASE 52.3 · CAND1 ub1024 52.8 (r2pp 491.7) · CAND2 ub1024+bs 57.4 (r2pp 494.4, 14.17 GiB) ·
**CAND4 nc22 ub512 d3 -bs 61.8–61.9 (r2pp 294.3, 13.83 GiB) ← promoted** ·
CAND3 nc23 ub1024 51.8 (r2pp 464.7, 13.71 GiB).

**threads_ab** (102K): t8/tb8 **61.4** vs t8/tb16 55.2 → SMT oversubscription hurts.

**ab_sweep** (102K): BASE 55.0 · A-d2 54.6 (r2pp 289.6/50.5) · B1-n23d3 53.8 · B2-n23d2 50.8 ·
C-n23d3ub1024 55.8 (r2pp 489.5) → d2 never beats d3.

**engine32** (32K gate, N=3) — the tg leaderboard:
**Q8BASE q8_0 nc21 ub512 d3 -bs: meanTg 62.2, r2pp 308.6, r2tg 66.4, 13.70 GiB ← best tg ever** ·
Q8UB1024: 58.5 (r2pp 524.6) · UB1024 q4: 55.6 (r2pp 520.4) · BASE32 q4: 54.9 ·
NC17 q4: 48.7 · MOECACHE512: **15.7 (collapse)** · BATCH par16 conc8/16 aggregate: **22.1 / 25.8 tok/s total** (per-stream 2.8/1.6 — batching is *slower* than single stream).

**titan_engine Phase 1** (32K, Q8UB1024 + draft-path knobs): plain 53.9 · dub256 56.3 ·
poll100 56.3 · psplit25 53.6 → all < Q8BASE 62.2, **no promotion**.

**f16_ub256**: F16 KV needs nc24–28 on 16 GB RAM (51K: pp 243–279/tg 52–59; 102K: pp 190–233/tg 43–48);
asym K=f16/V=q8_0 nc24 @102K: pp 275.5/tg 52.6/14.21 GiB. **ub1024@256K: r2pp 252→418 (+66%),
tg ~31, 12.73 GiB, needle 3/3, stable** (64K-prompt check pp 383).

**ncmoe_ladder** (32K q8_0, the placement sweep):
nc21 (locked Q8BASE) **62.2** · nc23: 55.2 (r2pp 286.8, 12.79 GiB) · nc25: 50.9 (r2pp 245.0, 11.88 GiB) ·
nc19 probe: r2pp 211.1/tg 55.0 · nc17 probe: r2pp 87.9/tg 30.9 (peakP 14.37–14.39 GiB).
→ NC21 is the optimum; both directions worse (see §7).

**proc_tuning** (32K, Stage-A OS tuning probes vs same-position CTL):
CTL r2pp 195.8/tg 59.4 · PIN(affinity 0x5555) 191.4/58.2 · PIN+PRIO 192.9/59.2 ·
PIN+PRIO+WS12 192.6/58.4 (WS-lock syscall failed, needs privilege).
→ Untuned ≈ tuned: **no-promote**, full runs cancelled.

## 6. Byte audit — where a token's time goes (NC21 @32K q8, per target pass)

| stream | bytes/pass | tier | ideal time |
|---|---|---|---|
| Dense weights (SSM+attn+shared-exp+router) | 2,009,427,456 | VRAM | |
| lm_head (full vocab, every token) | 540,344,320 | VRAM | |
| GPU experts (20 layers × top8) | 315,627,360 | VRAM | |
| KV read @32K q8_0 | ~356,500,000 | VRAM | |
| **GPU total** | **≈3.23 GB** | 624 GB/s | **~5.2 ms ideal, ~8 ms realistic** |
| CPU experts (21 layers × top8) | 331,408,728 | RAM, computed on CPU | mem 8.7 ms @38 GB/s; **dequant compute 26–42 ms (EST)** |
| Engram rows | ~72 B × few lookups | RAM/NVMe random | bytes trivial, pages expensive |

Measured: 62.2 tg = 16.08 ms/token; with MTP d3 (~3.5 tok/pass at ~85% json acceptance)
one pass ≈ 50–57 ms. **CPU tier ≈ 70% of pass time; GPU ≈ 15%.**
RAM budget: process peak RAM ≈ 15.3 GiB of 15.385 GiB (OS reports ~0 free, standby ~66 MiB).
CPU-expert working set (9.9 GiB @nc21) + engram hot pages compete for pagecache.
Faults/token: NC21 ~102 KiB · NC19 ~2.4 MB · NC17 ~2.7 MB · NC25 ~0.6 MB (json cells).
VRAM residency check NC21: 9.41 (GPU experts) + 2.71 (dense) + 0.33 (KV) + ~1.2 (buffers) ≈ 13.65 ≈ measured 13.70 ✓.

## 7. What we need

- **Target: 100+ tg single-stream** (from 62.2 → +61%; pass budget ~35 ms vs current ~50–57 ms, i.e. −35–40% pass time) at 32K first, ideally re-validated @102K.
- Hard constraints: proc VRAM ≤14.5 GiB target (dedicated ≤15.20 GiB observed gate);
  RAM is 15.385 GiB total — OS+gateway+monitor+server must coexist;
  needle retrieval 3/3 and valid JSON required for any promotion;
  **no silent quality loss** (any quant/expert-skip trade needs explicit owner approval + quality gate);
  CAND4 102K default stays until a candidate passes 32K N=3 gates AND 102K revalidation.
- Environment: Windows, Vulkan (RDNA3), prebuilt llama.cpp b13016; source build possible
  (cmake/ninja/git present, MSVC unverified). No CUDA anything (AMD card).

## 8. What we can NEVER do on this PC (hard limits)

1. **Fit all experts in VRAM**: experts alone are 20,703,084,544 B (19.28 GiB) > 17,179,869,184 B card — before dense/KV/buffers. ~9.4 GiB of experts is the practical GPU ceiling at nc21.
2. **Fit the working set in RAM**: CPU experts (9.9 GiB @nc21) + engram table (10.73 GiB) = 20.6 GiB > 15.385 GiB RAM. Pagecache thrash is structural; only locality (hot experts) keeps NC21 at ~102 KiB faults/token.
3. **Reach 100 tg with UD-Q4_K_M via configuration**: every config lever is measured (§5);
   the remaining pass time is CPU dequant-compute on 21 layers fed by SINGLE-channel RAM
   (48 GB/s theoretical — half of dual-channel). No flag changes the bytes: 331 MB of CPU
   experts + ~525M active params must be dequantized per pass regardless.
4. **Use CUDA/TensorRT/vLLM-NVIDIA paths**: RX 7800 XT is AMD (HIP/Vulkan only). Strata-style
   engines exist (expert slot-pool cache in VRAM, CPU-miss compute, spec-decode default) but
   require ≥32 GB RAM (all experts resident) — we have 15.385 GiB.
5. **Batch our way to aggregate 100**: measured aggregate at conc 8/16 is 22.1/25.8 tok/s TOTAL.
6. **Beat the GPU-side floor**: GPU already runs at ~15% of pass time; even infinite GPU
   speed caps tg at ~62.2 × (57/49) ≈ 72 (EST from §6 split).

## 9. Measured dead ends (do not retry as-is)

- `--moe-cache-mib 512`: tg collapses 62→15.7 (graph fragmentation in llama.cpp).
- ncmoe ≤19: VRAM-spill cliff (pp 88–211, tg 31–55, 2.4–2.7 MB faults/token).
- ncmoe ≥23: +2 layers ≈ −7 tg each step (more CPU dequant bytes/pass).
- ub1024 for decode: +65–73% prefill, −6–9 tg @32K. Banked as prefill profile only.
- Draft-path knobs (dub/poll/p-split): ±3% noise. d2 < d3 always. tb16 < tb8.
- OS tuning (affinity 0x5555 / priority / WS-lock): CTL ≈ tuned. Power plan already Ultimate.
- F16 KV at 102K+: needs nc26–28, tg 43–48 — strictly worse than q4_0/q8_0 here.

## 10. Open questions for you (the solution we want)

1. CPU dequant-compute is ~70% of pass time: is there a faster fused Q4_K_M matvec for
   Zen 4 (AVX-512/VNNI) or a llama.cpp patch (thread-pool overlap of CPU-expert nodes with
   GPU dense nodes to hide the ~8 ms GPU time and sync gaps)? Quantify expected gain.
2. Hot-expert slot-pool cache (Strata-style) in the ~1.3 GiB VRAM headroom that exists at
   nc25 (peakP 11.88) — can CPU-miss experts be computed from RAM while GPU hits run, given
   15.385 GiB RAM total? What cache policy beats LRU here (routing locality data exists in logs)?
3. Engram (10.73 GiB random-row table): prefetch next-token rows during current compute?
   Compress rows (72 B → ?)? Pin hot rows? Faults/token budget at NC21 is ~25 pages — worth?
4. Lighter expert quant (IQ3/IQ2-class, bytes ×0.6/×0.4): EST tg 95–125 by byte math —
   what quality gates (perplexity/needle/repetition) would you require before accepting?
5. Any fundamentally different placement: split experts *within* layers across CPU/GPU
   (per-expert, not per-layer), or asymmetric KV/quantization per layer, given the
   layer-type mix (30 SSM + 10 full-attn + MTP head)?
6. Is there any way to cut the 2.55 GiB/token dense stream (lm_head 0.54 GiB is 21% of it)?

## 11. Where everything lives

- Repo: `C:\Users\SAKISAKI\TITAN AI MODUL` (GitHub: elouardighi/titan-layer)
- Raw data: `data/bench/*/ *.jsonl` (520 rows) + `*_summary.txt`; charts `docs/assets/*.svg`
- Docs: `README.md`, `REPRODUCE.md` (exact flags/results), `docs/TITAN-100TPS.md` (100-tg plan),
  `docs/TITAN-CPU-GPU-PATH.md` (CPU/RAM/GPU path stages), `docs/TITAN-ENGINE-AUDIT.md`
- Code: `titan_layer/engine.py` (launch + Stage-A tuning, default OFF), `titan_layer/brain.py`
  (byte-exact tensor inventory/warming), `scripts/bench_matrix.py` + per-suite harnesses
  (`engine32.py`, `ncmoe_ladder.py`, `proc_tuning_ab.py`, …)
- Reproduce any number: each suite script is resume-safe and writes JSONL with full config per row.
