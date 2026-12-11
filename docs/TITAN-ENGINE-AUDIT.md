# TITAN ENGINE — audit & bottleneck report (Phase 0/1)

Date: 2026-12-11 · Branch: `feature/titan-engine-amd` · Backend: stock llama.cpp b13016 Vulkan (reference)

## 1. Current integration audit

- **Launch:** `titan_layer/engine.py:Engine.start()` spawns `llama-server.exe`
  with `ServerConfig.to_args()`; readiness is log-driven (`listening on…`) +
  `/health`; startup kills orphan `llama-server.exe` processes first.
- **Placement:** `Brain.apply_placement()` models per-tensor residency:
  `engram → NVMe` (includes `per_layer_token_embd`), `mtp → VRAM`,
  expert tensors of layers `< ncmoe` → RAM, everything else by `-ngl`.
  The gateway additionally forces `-ot .*per_layer_token_embd.*=CPU` and
  the engine runs `--lazy-mode on --cache-ram 0` in the promoted default.
- **Warmup:** Stage 1 `Brain.warm(1.0)` sequentially pre-reads all RAM-tier
  expert tensors (32K/nc21: 63 tensors, 9.39 GiB; 102K/nc22: 66 tensors,
  9.84 GiB) into the OS page cache. Stage 2 (engine `_warmup`) issues tiny
  completion/chat calls plus one ~2K mixed-vocab prefill to compile Vulkan
  graphs and pre-fault hot expert buckets.
- **Gateway:** single generation semaphore (serialises requests), SSE status,
  `/api/brain/warm|cancel|probe-experts`, orphan cleanup on shutdown.

Measured placement (nc21, 32K): VRAM 12.60 GiB model tensors, RAM 9.39 GiB
experts, NVMe 10.77 GiB (per-layer table 11,520,258,048 B = 10.73 GiB).
(nc22, 102K default config): RAM experts 10.57 GiB warmed at load.

## 2. Evidence-ranked bottlenecks (from existing suites)

| # | bottleneck | evidence | lever |
|---|---|---|---|
| 1 | **Cold expert page-ins at prefill** (first request) | retrieval1 pp ≪ retrieval2 pp in every fresh load (e.g. CAND4 @102K r1 179–187 vs r2 286–294; engine32 BASE32 r1 290 vs r2 301 after full warm, pages 25k/s → 5k/s). Log: first 8K prefill 180 tok/s vs repeat 290 tok/s on the same prompt. | Stage-1 warm (done) + Stage-2 synthetic prefill (done). Remaining gap ≈ first-touch of the *specific* experts a prompt routes to — not fixable by generic warming alone. |
| 2 | **Draft/verify scheduling & acceptance variance** | MTP acceptance swings 37–99% by workload/run; tg gates failed on variance, not mean (verify3/verify34). moe-cache collapse (below) proves decode is transfer-bound, not draft-bound. | `--spec-draft-n-ubatch`, `--spec-draft-p-split`, `--poll` tuning — **Phase 1 prototype running** (`scripts/titan_engine.py`). |
| 3 | **CPU expert compute / PCIe transfer per token** | 21–22 of 41 layers’ experts live on CPU; every decode step must compute or transfer them. NC17 (more GPU experts) is *slower* (mtg 48.7) — VRAM pressure + transfers dominate. `--moe-cache-mib 512` collapses tg to ~15–20 tok/s (cache thrash + upload cost) — ruled out. | Expert hot-set residency (LRU) is the real custom-engine prize, but stock `--moe-cache-mib` path is already measured harmful; a custom pinned-buffer path would need its own prototype + gate. |
| 4 | **Prefill batching** | `-ub 1024` lifts pp +65–73% everywhere (300→520 @32K, 298→492 @102K, 252→418 @256K) with tg intact on medians; VRAM cost +0.18–0.59 GiB. | Already exploited in fast profiles; 102K default keeps ub512 for VRAM headroom (14.17 vs 13.83 GiB). |
| 5 | **KV precision vs capacity** | q8_0 @32K tg 62.2 > q4_0 54.9 (same nc21) — quality of attention math matters at small ctx; at 102K+ q4_0 wins by freeing VRAM for experts. F16 @102K needs ncmoe 26–28 and loses pp/tg despite quality. | Per-context KV policy (32K fast profile is q8_0; 102K default stays q4_0). |
| 6 | **Synchronization / polling** | Not yet isolated; `--poll` exists in b13016 (default 50) and is untested on this stack. | Included in Phase 1 (`--poll 100 --poll-batch 1`). |
| 7 | **Batch aggregate throughput** | `--parallel 16`, conc 8/16: agg **22.1 / 25.8 tok/s total**, per-stream 2.8 / 1.6 tok/s (ctx 131072). Single-stream is ~55–62 tok/s. Batching *hurts* here — KV/slot division + scheduling. | **Rejected.** No “10× aggregate” claim survives measurement on this box. |

## 3. What Phase 1 is testing now (`scripts/titan_engine.py`)

32K gate, full warm, N=3 × 6 cells, vs locked Q8BASE (mtg 62.20 / r2pp 308.55 / peakP 13.70):

- `Q8UB1024` — combined pp+tg winners (replication check)
- `Q8UB1024-dub256` — `--spec-draft-n-ubatch 256` (spare VRAM on draft path)
- `Q8UB1024-poll100` — `--poll 100 --poll-batch 1` (spin-wait vs sleep latency)
- `Q8UB1024-psplit25` — `--spec-draft-p-split 0.25` (more aggressive splitting)

Promotion to a *candidate default* requires median tg > 62.20 **and**
r2pp ≥ 308.55 **and** peakP ≤ 14.50 GiB. The CAND4 102K default does not
change on 32K evidence alone — any winner is re-validated at 102K first.

## 4. Decision so far

1. **Stay on Vulkan-fork path (llama.cpp + TITAN tuning).** Every measured
   win so far (ub1024, `-bs`, warming, placement) is a config/scheduling win
   on the existing backend, not a kernel rewrite.
2. **ROCm/HIP is deferred to Linux/CachyOS** — on Windows it adds toolchain
   risk (RDNA3 consumer support) for an expected ±0–15%, and cannot be
   gated by the existing Windows harness honestly today.
3. **Custom kernels (Phase 3)** remain gated: prototype only after Phase 1
   shows remaining headroom that config cannot capture, and promote only
   on 32K medians + 102K re-validation.
