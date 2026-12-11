# Reproduce TITAN LAYER speeds — exact configs + full results

Qwen4-35B-A3B (UD-Q4_K_M, split GGUF) on an **RX 7800 XT 16 GB**,
Ryzen 7 8700F (8c/16t), **16 GB DDR5**, PCIe NVMe, llama.cpp **b13016 Vulkan**.
Every number below was measured on this PC. Raw rows: `data/bench/**/*.jsonl`.

VRAM here means **process peak VRAM** unless marked “dedicated” (system-wide
incl. desktop). Caps used throughout: ≤14.5 GiB target.

---

## 1. The winning default (promoted CANDIDATE-4)

```text
llama-server -m Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf \
  -c 102400 -ctk q4_0 -ctv q4_0 \
  -fa on -np 1 -ncmoe 22 -ngl 99 \
  --spec-type draft-mtp --spec-draft-n-max 3 --spec-draft-p-min -1 \
  --backend-sampling \
  -b 2048 -ub 512 -t 8 --threads-batch 8 \
  --lazy-mode on --cache-ram 0 \
  -ot ".*per_layer_token_embd.*=CPU" \
  --host 127.0.0.1 --port 1235 --jinja --metrics --slots --no-webui
```

Environment: `HIP_VISIBLE_DEVICES=-1` (AMD: keeps ROCm/HIP off the Vulkan path).

**Measured (N=3 medians, full warm):**

| cell | pp tok/s | tg tok/s | accept % |
|---|---|---|---|
| retrieval2 (8k doc) | 294.3 [291..300] | 60.4 [58..61] | 78.6 |
| json1 / json2 (2k/400) | 251.3 / 256.9 | **68.6 / 69.9** | 94.9 |
| prose1 / prose2 | 250.2 / 251.8 | 51.6 / 58.8 | 62.1 / 75.7 |

Mean tg **61.86** (+18% vs the pre-`-bs` BASE). Process VRAM **13.83 GiB**.

Two things you must do to see these numbers (cold first requests are ~half):

1. **Full expert warm** after load — page all CPU-resident MoE tensors
   (the `-ncmoe 22` layers, 10.57 GiB) into the OS cache. TITAN does this
   automatically on Load; manually: read those file ranges sequentially
   (or warm via the BRAIN page). Takes ~10–20 s at ~500–1300 MB/s.
2. **Stage-2 synthetic warmup** — one tiny completion + one ~2k-token
   mixed-vocab prefill right after the server is healthy (compiles shaders,
   pre-faults hot expert/table rows). First real retrieval still dips
   (pp ~140–185) but steady state is reached from request #2.

And never run two `llama-server` processes: an orphan competes for VRAM
and the page cache and collapsed prefill from ~290 to ~50 tok/s when we
measured it. TITAN kills orphans before every spawn and on shutdown.

---

## 2. The other profiles worth knowing

| profile | flags (delta from §1) | measured | use when |
|---|---|---|---|
| **Max prefill** | `-ub 1024` (ncmoe22, `-bs`) | r2 pp **491.7** [482..495], tg ~52.7 | ingesting huge docs; costs +0.34 GiB process VRAM (14.17) |
| **Max prefill + VRAM trim** | `ncmoe 23`, `-ub 1024`, `-bs` | r2 pp **464.7**, proc 13.71 GiB | pp speed with tighter VRAM; prose decode weaker |
| **MTP off** | remove `--spec-type…`, `-bs` off | pp up to **289.2** (warm50), tg ~33 | pure prefill / retrieval, needle checks |
| **Pure speed 32k** | `-c 32768 -ctk q8_0 -ncmoe 21` + MTP d3 + `-bs` | mean-tg **62.2** (r2 66.4), acc 84.9% | small-context chat (32K gate winner) |
| **Fast prefill 32k** | `-c 32768 -ctk q8_0 -ncmoe 21` + MTP d3 `-ub 1024` `-bs` | r2 pp **524.6**, mean-tg 58.5 | 32k ingestion at max speed |
| **Max context 256k** | `-c 256000 -ctk q4_0 -ncmoe 26`, MTP off | pp 229.1, tg 28.9, needle 3/3, 14.16 GiB | longest stable context (MTP-on 256k not yet beaten) |
| **Max context + ub1024** | same + `-ub 1024` | r2 pp **418.0** (+66%), tg ~31, VRAM 12.73 GiB | 256k prefill, stable (64k check pp383 needle 3/3) |
| **F16 KV (asym.)** | `K=f16 V=q8_0` ncmoe24 @102k + MTP d3 | pp 275.5, tg 52.6, 14.21 GiB | best F16 tradeoff on 16 GB RAM |
| **F16 KV (full)** | `K=V=f16` ncmoe26–28 @102k | pp 190–233, tg 43–46 | quality/variance play; needs heavy offload |
| **Gated MTP** | `--spec-draft-p-min 0.70` | acc **97–99%**, tg ~50 | when draft quality matters more than raw tg |
| **MoE-cache ❌** | `--moe-cache-mib 512` | tg collapses to **~15** | never enable (measured disaster) |

Threading: `-t 8 -tb 8` beat `-t 8 -tb 16` on this 8c/16t CPU
(mean-tg 61.3 vs 55.2) — SMT contention hurts both phases. Don't oversubscribe.

---

## 3. Full results archive (468 measured runs)

### Main matrix — 67 rows (`data/bench/benchmark_runs.jsonl`)
Contexts 32k→256k × KV q8_0/q4_0 × MTP off/d2/d3 × workloads
(retrieval/needle, JSON, prose), 90%-filled prompts, 512 out, needle 10/50/90%.

Best tg per context (PASS): 32k **61.0** · 51k **56.4** · 102k **61.1** ·
153k 29.8 · 204k 31.1 · 256k 28.9. Best pp: 51k q4_0 **269.9** (MTP off).

### Fast suite — 21 rows (`data/bench/fast_suite/`)
PP check, residency A/B/C (cold pp139 → warm50% **pp289.2** → warm100% pp267.9),
peak-TK MTP variants (gating → 97–99% acceptance), first max-context steps
(131072: pp224.9/tg22.2 needle 3/3).

### A/B/C sweep — 30 runs (`data/bench/ab_sweep/`)
d2 < d3 on retrieval tg (50.5 vs 57.0); ncmoe23 trims VRAM to 13.37 GiB free;
**ub1024 prefill breakthrough: 489.5 pp/s**.

### N=3 verification — 54 runs (`data/bench/verify3/`)
BASE / CAND1 (ub1024) / CAND2 (ub1024+`-bs`): medians in §1–2 above;
both ub1024 candidates failed only the VRAM gates (proc 14.17).

### CAND3/CAND4 — 36 runs (`data/bench/verify34/`)
CAND4 (the promoted default) medians in §1. CAND3 prose acceptance collapsed
(48%) — context/workload sensitivity is real; use medians, never single runs.

### Threads A/B — 36 runs (`data/bench/threads_ab/`)
tb16 rejected (see §2).

### 256k MTP — partial (`data/bench/mtp256/`)
256k q4_0 off: JSON pp137.5/tg27.3, prose pp175.9/tg25.4. MTP variants in
progress at time of writing.

### 32K gate — 111 rows (`data/bench/engine32/`)
BASE32 / UB1024 / MOECACHE512 / NC17 / Q8BASE / Q8UB1024 + batch aggregate.
Medians: Q8BASE mean-tg **62.20** (tg winner) · Q8UB1024 r2pp **524.6**
(pp winner) · moe-cache tg **15.74** (rejected) · batch agg only
**22.1 / 25.8 tok/s** at conc 8/16 (rejected — slower than single-stream).

### F16 KV + ub1024@256k — 39 rows (`data/bench/f16_ub256/`)
F16 needs ncmoe24–28 on 16 GB RAM (pp 190–279); asymmetric K=f16/V=q8_0
best (275.5/52.6). ub1024@256k: retrieval pp **252→418** (+66%), stable.

### TITAN ENGINE Phase 1 — 72 rows (`data/bench/titan_engine/`)
Draft-path tweaks (dub256 / poll100 / psplit25): mean-tg 53.6–56.3, pp
513–528 — **none beats Q8BASE 62.20; no promotion.** See
`docs/TITAN-ENGINE-AUDIT.md`.

---

## 4. Connect TITAN to OpenCode and other platforms

TITAN exposes a standard OpenAI-compatible API, so any client works.
Gateway: `http://127.0.0.1:1234/v1` · Model id sent by the gateway:
`qwen3.5-35b-a3b-titan` (the gateway's legacy id — the underlying weights are
Qwen4-35B-A3B UD-Q4_K_M). No API key needed (local only).

### OpenCode (verified on this PC)

Add this provider to your global `~/.config/opencode/opencode.jsonc`
(or a project `opencode.jsonc` in your repo root):

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "providers": {
    "titan-layer": {
      "name": "TITAN LAYER (local Qwen4-35B-A3B)",
      "package": "@opencode/ai/providers/openai-compatible",
      "settings": {
        "baseURL": "http://127.0.0.1:1234/v1",
        "headerTimeout": 600000,
        "chunkTimeout": false
      },
      "body": { "chat_template_kwargs": { "enable_thinking": false } },
      "models": {
        "qwen4-35b-a3b-titan": {
          "modelID": "qwen3.5-35b-a3b-titan",
          "name": "Qwen4 35B A3B UD-Q4_K_M (TITAN, 100K, MTP)",
          "capabilities": { "tools": true, "input": ["text"], "output": ["text"] },
          "limit": { "context": 102400, "output": 8192 }
        }
      }
    }
  }
}
```

Then pick it in `/models`, or run headless:

```powershell
opencode run -m titan-layer/qwen4-35b-a3b-titan "Reply with exactly: TITAN_OK"
# -> TITAN_OK   (verified end-to-end on this machine)
```

Notes that matter: keep `chat_template_kwargs.enable_thinking=false` in the
provider `body` (Qwen thinking tokens otherwise eat your generation budget),
keep the long `headerTimeout`/`chunkTimeout` (102k prefills take minutes),
and set `limit.context` to what you actually loaded (102400 default;
lower it if you load a smaller context).

### LM Studio

LM Studio cannot serve TITAN's gateway, but you can point it at the *same*
llama.cpp flags (LM Studio → model → load settings): context 102400,
KV cache Q4_0, GPU offload with ~22 MoE layers on CPU, `--parallel 1`,
flash attention on. You lose TITAN's expert warming, orphan hygiene, and
`--cache-ram 0` — expect the cold numbers in §3 until it warms up.

### Ollama / llama.cpp direct

If you skip TITAN entirely, run the server command in §1 directly and use
`http://127.0.0.1:1235/v1` as the base URL (model id = the GGUF filename).
Ollama users: `ollama` serves its own registry models; to use this GGUF,
create a Modelfile pointing at the local file, or simply use llama-server.

### Any OpenAI-compatible client (curl)

```powershell
curl http://127.0.0.1:1234/v1/chat/completions `
  -H "Content-Type: application/json" `
  -d '{ "model": "qwen3.5-35b-a3b-titan",
        "messages": [{"role":"user","content":"Hello"}],
        "max_tokens": 512, "stream": false,
        "chat_template_kwargs": {"enable_thinking": false} }'
```

Endpoints: `/v1/models`, `/v1/chat/completions`, `/v1/completions`,
`/health`, `/status`, `/metrics`. Requests are serialised (single permit)
so shared SSM/KV state can never be corrupted by concurrent clients —
that's why `--parallel 1` is mandatory with MTP on.

---

## 5. Gotchas that cost us hours

- **`per_layer_token_embd` (10.7 GiB IQ4_NL table)** must stay off VRAM:
  `-ot ".*per_layer_token_embd.*=CPU"` + `--lazy-mode on`. Default placement
  eats the whole card before KV.
- **`--cache-ram 0`** — the default 8 GiB host prompt cache will fill your RAM.
- **Context guard**: always confirm served `n_ctx` (via `/props`) matches the
  request; a silent shrink poisons labels.
- **MTP needs `--parallel 1`** and is workload-sensitive: JSON/code grounded
  in a document accepts 67–98%; free-form prose 37–70%. Measure acceptance,
  don't assume the headline speedup.
- **First-request tax is real**: cold pp ~140 vs warm ~290. Warm experts
  before benchmarking, discard warmup iterations.
- **Process VRAM ≠ dedicated VRAM**: dedicated includes desktop/other apps.
  Gate on process peak; report both.
- `--spec-draft-mtp-vocab` does **not** exist in b13016. `--moe-cache-mib`
  exists but duplicates mmap page cache in VRAM — skipped on 16 GB RAM.

## 6. Step-by-step: from zero to running (exe or git)

You need: Windows 10/11 x64, ~40 GB free disk (model) + ~2 GB (app),
and a Vulkan GPU. The model file is **not** in this repo (too large for Git) —
you download it in step 3 below either way.

### Path A — release exe (fastest, no build)

```powershell
# 1) Download the release asset (TITAN.LAYER.exe) from
#    https://github.com/elouardighi/titan-layer/releases/tag/v1.0
#    Put it in a folder, e.g. C:\TITAN\
mkdir C:\TITAN; cd C:\TITAN
# 2) Double-click TITAN.LAYER.exe
#    -> a console opens and the dashboard starts. Keep that window open.
# 3) Open http://127.0.0.1:1234  ->  Models page
# 4) Get the model (pick ONE):
#    a) Models -> "Download new models" -> Qwen4-35B-A3B UD-Q4_K_M -> Download
#       (shows live progress/speed; resumes automatically), or
#    b) manually download both shards from
#       https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF
#       (Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf  ~22 GB + shard 2 ~11 GB)
#       into  <exe folder>\models\titan\
# 5) On the Models page: Installed models -> your Qwen4 shard -> "Use"
#    (marks it active; persists across restarts in active-model.txt)
# 6) Leave Context=102,400, Saved profile = ★ Best context+speed preset,
#    press "Load model". The gateway auto-warms all experts (~10-20 s).
#    BRAIN page shows VRAM/RAM going green; engine badge must say "ready".
# 7) Test: Chat tab -> send "Reply with exactly: TITAN_OK"
#    -> answers TITAN_OK.  (First reply is slower — that's the cold tax.)
```

### Path B — from git (build it yourself)

```powershell
# Prerequisites: Python 3.12+, Node 18+, Git
git clone https://github.com/elouardighi/titan-layer.git
cd titan-layer
pip install -r requirements.txt
cd web; npm install; npm run build; cd ..
# llama.cpp binaries ship in vendor/llama.cpp/b13016/ (Vulkan build).
# If missing, drop a llama.cpp Vulkan release there (llama-server.exe + DLLs).
python titan.py serve --host 127.0.0.1 --port 1234
# -> open http://127.0.0.1:1234 and continue at Path A step 4.
```

Optional: build your own exe instead of downloading one:

```powershell
.\build_exe.bat   # builds web UI + PyInstaller exe with the TITAN icon
.\dist\"TITAN LAYER.exe"
```

### Path C — no TITAN at all (raw llama-server)

```powershell
cd vendor\llama.cpp\b13016
.\llama-server.exe -m <path>\Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf `
  -c 102400 -ctk q4_0 -ctv q4_0 -fa on -np 1 -ncmoe 22 -ngl 99 `
  --spec-type draft-mtp --spec-draft-n-max 3 --backend-sampling `
  -b 2048 -ub 512 -t 8 --threads-batch 8 --lazy-mode on --cache-ram 0 `
  -ot ".*per_layer_token_embd.*=CPU" --host 127.0.0.1 --port 1235
# test: curl http://127.0.0.1:1235/v1/models
```

### Troubleshooting the first run

| symptom | fix |
|---|---|
| `model not found` | shards must sit in `models\titan\` with exact names; select via Models → Use |
| Load spins forever | check the Logs tab; kill stray `llama-server.exe` (TITAN does this automatically on Load) |
| pp ~140 on first prompt | normal cold tax — second prompt hits ~290 pp; wait for auto-warm to finish |
| Page looks old | hard-refresh `Ctrl+Shift+R` (the UI is rebuilt into the exe) |
| OpenCode model missing | TITAN gateway must be running (`python titan.py serve` or the exe) before `/models` lists it |

---

## 7. Re-run it yourself

```powershell
# 1) get the model (unsloth/Qwen4-35B-A3B-GGUF, UD-Q4_K_M split) into models/titan/
# 2) point TITAN at it (or just run the server command in §1 directly)
python titan.py serve --host 127.0.0.1 --port 1234   # TITAN LAYER gateway
# 3) suites (each resume-safe, writes JSONL + summary under data/bench/<suite>/):
python scripts/bench_matrix.py --profile everything --contexts 32768,51200,102400,153600,204800,256000 --port 1235
python scripts/fast_suite.py
python scripts/ab_sweep.py
python scripts/verify3.py
python scripts/verify34.py
python scripts/threads_ab.py
python scripts/mtp256.py
```
