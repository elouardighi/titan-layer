<div align="center">

![TITAN LAYER — 1,092 pp/s · 108.5 tg/s · 256,000 ctx · 12.81 GiB VRAM](docs/assets/hero-v3.svg?v=3)

# TITAN LAYER

**Qwen4-35B-A3B, tuned to the metal on an RX 7800 XT 16 GB — 787 measured runs.**

[![Build](https://img.shields.io/badge/llama.cpp-b13016%20Vulkan-1f6feb)](https://github.com/ggml-org/llama.cpp)
[![Model](https://img.shields.io/badge/Qwen4--35B--A3B-UD--Q4_K_M-8957e5)](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)
[![Runs](https://img.shields.io/badge/benchmark--runs-787-238636)](#-every-profile-measured)
[![License](https://img.shields.io/badge/license-MIT-blue)](#license)

[REPRODUCE.md](REPRODUCE.md) · [Raw data](data/bench/) · [Charts](docs/assets/)

</div>

---

## ⚡ Headline numbers (promoted default, N=3 medians, warm)

| metric | value |
|---|---|
| Context | **102,400 tokens** (q4_0 KV) |
| Prefill `pp` | **294 tok/s** (max-prefill profile: **494**) |
| Decode `tg` | **61.9 tok/s mean** (JSON 68.6 / 69.9) |
| Process VRAM | **13.83 GiB** (cap 14.5) |
| Needle retrieval | **3/3** at 10/50/90% depth |
| Prefill record ⚠️ | **1300.2 tok/s** (IQ2-NC5-1024 @102K — needle fails, see below) |
| Decode record ⚠️ | **108.5 tok/s mean** (ISTA32-NC0 @32K — retrieval needle 2/3) |
| Benchmarks | **787 measured runs** (raw JSONL in `data/bench/` + `phase*/results/`) |

### 🆕 Latest tests (Dec 10–13) — full results

![ubatch 1024 at 256k — full results (pp + tg + VRAM)](docs/assets/ub1024-256k-full.svg)

![F16 KV on 16 GB RAM — full results (pp + tg + VRAM)](docs/assets/f16-kv-full.svg)

![32K gate — mean tg by config](docs/assets/engine32-gate.svg)

![Phase 1 draft-path tweaks — none beats Q8BASE](docs/assets/phase1-draft.svg)

![IQ2_XS prefill @102K — up to 1300 tok/s (needle fails on most configs)](docs/assets/iq-pp-speed.svg)

![Decode @102K — IQ2 acceptance ~60% caps tg despite smaller bytes](docs/assets/iq-tg-speed.svg)

![256K hunt — B1 record stands; MTP-on and ub2048 collapse](docs/assets/hunt256.svg)

![ISTA IQ2_S prefill @102K — NC9 median 914 pp, needle-safe](docs/assets/ista-pp-speed.svg)

![ISTA NC9 needle gates — 3/3 at 100K and 250K prompt depths](docs/assets/ista-needle-gates.svg)

![ISTA @32K sweep — NC0 mean tg 108.5 (partial, operator-stopped)](docs/assets/ista32k-tg.svg)

```text
llama-server -c 102400 -ctk q4_0 -ctv q4_0 -fa on -np 1 -ncmoe 22 -ngl 99
  --spec-type draft-mtp --spec-draft-n-max 3 --backend-sampling
  -b 2048 -ub 512 -t 8 --threads-batch 8 --lazy-mode on --cache-ram 0
  -ot ".*per_layer_token_embd.*=CPU"
```

> Two things make those numbers real: **full expert warming** after load
> (10.57 GiB paged in, ~10–20 s) and the **stage-2 synthetic warmup**
> (tiny completions + one ~2k prefill). Cold first requests run at ~half
> speed — see the cold-penalty chart below. Details: [REPRODUCE.md](REPRODUCE.md)

---

## 🔧 Custom llama.cpp (branch `phase1a-perf`)

We forked llama.cpp at **b13016** (`fac2b15`) to attack decode directly.
Patches: [`patches/llama-b13016-phase1b/`](patches/llama-b13016-phase1b/) ·
Custom build: [release `custom-b13016-phase1b`](https://github.com/elouardighi/titan-layer/releases/tag/custom-b13016-phase1b)
(full evidence: [`TITAN-COMPLETE-REPORT.md`](TITAN-COMPLETE-REPORT.md), `phase1b/RESULTS.md`)

| experiment | result (server-mode, batch-4) |
|---|---|
| AVX-512 vecdot (Q4_K/IQ4_XS widening) | ≤ stock (43–70 vs 73 tg) — Zen4 double-pump + permute overhead |
| VNNI dpbusd (512b + masked ymm) | ≤ stock (64–69 vs 73) — correct but slower |
| Static slot-pool (hot experts → VRAM) | CPU loops −31% but copy/split tax → **−28% tg** |
| Pipeline parallelism (sched copies) | reserve needs 27.8–41.3 GiB buffers → allocation fails on 16 GB |
| Perf instrumentation (mul_mat/sched timers) | **kept** — 0.0% overhead, all splits above measured with it |

Production still runs **stock b13016** (fastest measured). Custom build is for research/A-B.

---

## 📊 Every profile, measured

| profile | ctx · KV · ncmoe · MTP · ub · bs | pp | tg | proc VRAM | use it when |
|---|---|---|---|---|---|
| **★ Promoted default** | 102400 · q4_0 · 22 · d3 · 512 · **-bs** | 294.3 | **61.9 mean** | 13.83 GiB | everyday chat/coding at 100k |
| Max prefill | 102400 · q4_0 · 22 · d3 · **1024** · -bs | **494.4** | 55.6 | 14.17 GiB | ingesting huge documents |
| Max prefill, trimmed | 102400 · q4_0 · 23 · d3 · 1024 · -bs | 464.7 | prose weak | 13.71 GiB | pp speed, tighter VRAM |
| BASE (pre-`-bs`) | 102400 · q4_0 · 22 · d3 · 512 · — | 298.1 | 52.3 | 13.83 GiB | reference point |
| MTP off | 102400 · q4_0 · 22 · off · 512 · — | 289.2 | ~33 | 14.02 GiB | pure prefill / needle checks |
| Gated MTP | 51200 · q4_0 · 22 · d3 p₀.₇₀ | ~236 | ~50.8, acc **97–99%** | 14.52 GiB | acceptance quality first |
| Fastest decode (32K) | 32768 · q8_0 · 21 · d3 · 512 · **-bs** | 308.6 | **62.2 mean** (r2 66.4) | 13.70 GiB | small-context max tg |
| Fastest prefill (32K) | 32768 · q8_0 · 21 · d3 · **1024** · -bs | **524.6** | 58.5 mean | 13.88 GiB | 32k ingestion at max speed |
| Max context | 256000 · q4_0 · 26 · off | 229.1 | 28.9 | 14.16 GiB | longest stable context |
| Max context + ub1024 | 256000 · q4_0 · 26 · off · **1024** | **418.0** | 31.1–31.9 | 12.73 GiB | 256k prefill +66%, stable |
| F16 KV (102K) | 102400 · K f16/V q8_0 · 24 · d3 | 275.5 | 52.6 | 14.21 GiB | best F16 tradeoff on 16 GB RAM |
| IQ2 prefill king ⚠️ | 102400 · q4_0 · **5** · d3 · **1024** · -bs | **1300.2** | ~74 ⚠️ | 12.74 GiB | max prefill; **needle fails** — not for retrieval |
| IQ2 balanced ⚠️ | 102400 · q4_0 · 13 · d3 · **1024** · -bs | **925.3** | ~62 ⚠️ | 10.93 GiB | pp speed; needle ✓ (r2) on this config only |
| IQ3 prefill | 102400 · q4_0 · 17 · d3 · **1024** · -bs | **665.9** | 45.7 | 14.05 GiB | uncensored IQ3_S; needle ✓, tg acceptance-capped |
| ISTA IQ2_S @102K | 102400 · q4_0 · 9 · d3 · **1024** · -bs | **914.5** med (1091.9 pass2) | 25.9-57.2 ⚠️ noisy | 12.13 GiB | clean GSQ IQ2_S; acc ~79%, retrieval needle 3/3 |
| ISTA needle gate @102K | ~100140 prompt · q4_0 · 9 · d3 · **1024** | 547.0 | 15.1-56.3 ⚠️ | 12.49 GiB | full-depth needle **3/3** @10/50/90%, acc 88.2% |
| ISTA needle gate @256K | ~250138 prompt · q4_0 · 9 · d3 · **1024** | 292.1 | 22.1 | 14.18 GiB | full-depth needle **3/3** @250K, acc 71.7%, paging-bound |
| ISTA32 NC0 @32K ⚠️ | 32768 · q4_0 · **0** · d3 · **1024** · -bs | **1716.0** | **108.5 mean** | 12.81 GiB | fastest decode measured; retrieval needle 2/3 (partial suite, stopped by operator) |
| d2 ❌ rejected | 102400 · q4_0 · 22 · d2 | 289.6 | 50.5 | 13.82 GiB | never beat d3 here |
| MoE-cache ❌ rejected | 32768 · q4_0 · 21 · d3 · moe-cache 512 | 315.8 | **15.7** | 14.01 GiB | cache thrash kills decode |
| tb16 ❌ rejected | `-t 8 -tb 16` | ≈290 | 55.2 (−10%) | 13.83 GiB | SMT hurts; keep tb8 |

<sub>pp = prompt processing (prefill) · tg = token generation (decode) · bs = backend sampling · N=3 medians unless noted. Raw rows: `data/bench/**/*.jsonl`.</sub>

### Speed charts

![Prefill speed by profile](docs/assets/pp-by-profile.svg)

![Decode speed by profile](docs/assets/tg-by-profile.svg)

![Scaling with context — prefill vs decode](docs/assets/context-scaling.svg)

![Best decode by context](docs/assets/tg-by-context.svg)

![Cold vs warmed prefill](docs/assets/warm-vs-cold.svg)

![Process VRAM by profile](docs/assets/vram-by-profile.svg)

![MTP acceptance by workload](docs/assets/acceptance.svg)

![Draft depth d2 vs d3](docs/assets/draft-depth.svg)

![Threads tb8 vs tb16](docs/assets/threads-ab.svg)

![KV q8_0 vs q4_0](docs/assets/kv-compare.svg)

![Decode by residency warm level](docs/assets/residency-tg.svg)

![First-request cold penalty](docs/assets/cold-penalty.svg)

![Max-context prefill ladder](docs/assets/max-ctx-pp.svg)

---

## 🏆 Why TITAN LAYER beats LM Studio for this model on this PC

Same `llama-server` engine underneath — the difference is **what TITAN does
around it**, all measured on this machine:

1. **Correct placement for Qwen4's 10.7 GiB per-layer table.**
   Generic loaders leave `per_layer_token_embd` to default placement; TITAN
   pins it to CPU + `--lazy-mode on`, so it never eats VRAM or RAM.
   Measured failure mode without this: the server dies/thrashes at 102k.
2. **Tuned expert residency.** `-ncmoe 22` (22 of 41 MoE layers on CPU) is the
   measured sweet spot at 102k/q4_0 (**13.83 GiB**). Offload-all spills past
   14.5 GiB; offload-none starves prefill.
3. **Full expert warming.** All 10.57 GiB of CPU experts are paged into the OS
   cache after every load (~10–20 s): first-request pp **139 → 289**,
   decode **27 → 58–69 tok/s**. LM Studio loads cold.
4. **MTP + backend sampling.** Built-in draft-MTP (d3) + GPU sampling (`-bs`)
   = **+18% mean tg** over the identical config without `-bs` (61.9 vs 52.3),
   acceptance 67–99% depending on workload.
5. **No RAM hoarding.** `--cache-ram 0` (llama.cpp's default host cache is
   8 GiB!) plus orphan-process hygiene — a single orphan server collapsed
   pp **290 → 50** when we measured it. LM Studio does neither.
6. **Measured, not guessed.** 468 runs across 10 suites, median gates before
   anything became default — rejected variants (d2, tb16, moe-cache,
   ub1024@ncmoe22) kept in the data so you can see *why*.

> **Honest limits:** MTP acceptance is workload-dependent (free-form prose can
> drop to ~40%, erasing the gain); `-ub 1024` prefill (494 pp) costs +0.34 GiB
> and needs ncmoe23 to stay in budget; 256k+MTP is still unproven.
> LM Studio remains nicer for one-click model browsing — TITAN wins on
> speed, context, and proof.

---

## 🚀 Quick start — step by step

**Path A — release exe (fastest):**
1. Download `TITAN.LAYER.exe` from the **[v1.0 release](https://github.com/elouardighi/titan-layer/releases/tag/v1.0)** into a folder (e.g. `C:\TITAN\`).
2. Double-click it — a console opens and the dashboard starts. Keep it open.
3. Open [http://127.0.0.1:1234](http://127.0.0.1:1234) → **Models**.
4. Get the model: **Download new models → Qwen4-35B-A3B UD-Q4_K_M → Download**
   (live progress, auto-resume) — or drop both shards from
   [huggingface.co/unsloth/Qwen4-35B-A3B-GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF)
   into `<exe folder>\models\titan\`.
5. **Installed models → Qwen4 shard → Use** (marks it active permanently).
6. Leave **Context 102,400** + the **★ Best context+speed** preset → **Load model**
   (auto-warms all experts, ~10–20 s; BRAIN page shows it filling).
7. **Chat tab** → send `Reply with exactly: TITAN_OK` → answers `TITAN_OK`.
   First reply is slower (cold tax) — that's normal.

**Path B — from git:**
```powershell
git clone https://github.com/elouardighi/titan-layer.git; cd titan-layer
pip install -r requirements.txt
cd web; npm install; npm run build; cd ..
python titan.py serve --host 127.0.0.1 --port 1234   # then Path A steps 3–7
```

Full walkthrough + troubleshooting: **[REPRODUCE.md §6](REPRODUCE.md#6-step-by-step-from-zero-to-running-exe-or-git)**

**Tuned on:** RX 7800 XT 16 GB · Ryzen 7 8700F · 16 GB DDR5 · PCIe NVMe.
Every flag, gate, and raw result: **[REPRODUCE.md](REPRODUCE.md)**

---

## 🔌 Use TITAN from OpenCode & other clients

TITAN serves an OpenAI-compatible API at `http://127.0.0.1:1234/v1`
(model id `qwen3.5-35b-a3b-titan`, no key needed). Full copy-paste configs
for **OpenCode, LM Studio, Ollama/llama.cpp direct, and curl** are in
**[REPRODUCE.md §4](REPRODUCE.md#4-connect-titan-to-opencode-and-other-platforms)**.
Short version for OpenCode (`~/.config/opencode/opencode.jsonc`):

```jsonc
{ "providers": { "titan-layer": {
  "name": "TITAN LAYER (local Qwen4-35B-A3B)",
  "package": "@opencode/ai/providers/openai-compatible",
  "settings": { "baseURL": "http://127.0.0.1:1234/v1", "headerTimeout": 600000, "chunkTimeout": false },
  "body": { "chat_template_kwargs": { "enable_thinking": false } },
  "models": { "qwen4-35b-a3b-titan": {
    "modelID": "qwen3.5-35b-a3b-titan", "name": "Qwen4 35B A3B (TITAN, 100K, MTP)",
    "capabilities": { "tools": true, "input": ["text"], "output": ["text"] },
    "limit": { "context": 102400, "output": 8192 } } } } }
```

```text
opencode run -m titan-layer/qwen4-35b-a3b-titan "Reply with exactly: TITAN_OK"
```

## License

MIT — see `LICENSE` where present; model weights belong to their respective
authors (Qwen / Unsloth GGUF quantizations).
