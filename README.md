![TITAN LAYER hero â€” 494 pp/s Â· 61.9 tg/s Â· 102,400 ctx Â· 13.83 GiB VRAM](docs/assets/hero-main.svg)

## TITAN LAYER â€” measured Qwen4 speeds (RX 7800 XT 16 GB)

Promoted default (246 measured runs, full tables in **[REPRODUCE.md](REPRODUCE.md)**):

```text
llama-server -c 102400 -ctk q4_0 -ctv q4_0 -fa on -np 1 -ncmoe 22 -ngl 99
  --spec-type draft-mtp --spec-draft-n-max 3 --backend-sampling
  -b 2048 -ub 512 -t 8 --threads-batch 8 --lazy-mode on --cache-ram 0
  -ot ".*per_layer_token_embd.*=CPU"
```

Measured (N=3 medians, warm): **pp 294 tok/s Â· tg 60â€“70 tok/s Â· VRAM 13.83 GiB**.
Max-prefill variant (`-ub 1024`): **pp 492 tok/s**. Max context 256k: pp 229 / tg 29.
(Reproduce every number: `REPRODUCE.md`; raw rows in `data/bench/**/*.jsonl`.)

### Every profile, measured (N=3 medians unless noted)

| profile | ctx / KV / ncmoe / MTP / ub / bs | pp tok/s | tg tok/s | proc VRAM | when to use it |
|---|---|---|---|---|---|
| **â˜… Promoted default** | 102400 Â· q4_0 Â· 22 Â· d3 ungated Â· 512 Â· **-bs** | 294.3 | **61.9 mean** (json 68.6/69.9) | 13.83 GiB | everyday chat/coding at 100k |
| Max prefill | 102400 Â· q4_0 Â· 22 Â· d3 Â· **1024** Â· -bs | **494.4** | 55.6 (json 65.5/68.8) | 14.17 GiB | ingesting huge documents fast |
| Max prefill, VRAM-trimmed | 102400 Â· q4_0 Â· 23 Â· d3 Â· 1024 Â· -bs | 464.7 | prose weak (acc 48%) | 13.71 GiB | pp speed with tighter VRAM |
| BASE (pre-`-bs`) | 102400 Â· q4_0 Â· 22 Â· d3 Â· 512 Â· â€” | 298.1 | 52.3 mean | 13.83 GiB | reference point |
| MTP off | 102400 Â· q4_0 Â· 22 Â· off Â· 512 Â· â€” | 289.2 (warm50) | ~33 | 14.02 GiB | pure prefill / needle checks |
| Gated MTP | 51200 Â· q4_0 Â· 22 Â· d3 p_min 0.70 | ~236 | ~50.8, acc **97â€“99%** | 14.52 GiB | acceptance quality > raw tg |
| Fastest decode | 32768 Â· q8_0 Â· 21 Â· d3 | 43.2 (cached) | **61.0**, acc 86% | 13.78 GiB | small-context maximum tg |
| Max context | 256000 Â· q4_0 Â· 26 Â· off | 229.1 | 28.9 | 14.16 GiB | longest stable context, needle 3/3 |
| d2 (rejected) | 102400 Â· q4_0 Â· 22 Â· d2/nmin1 | 289.6 | 50.5 | 13.82 GiB | never beat d3 here â€” don't use |
| tb16 threads (rejected) | any Â· `-t 8 -tb 16` | â‰ˆ290 | 55.2 mean (âˆ’10%) | 13.83 GiB | SMT contention hurts; keep tb8 |

### Why TITAN LAYER beats LM Studio for this model on this PC

Same `llama-server` engine underneath â€” the difference is **what TITAN does
around it**, all measured on this machine (RX 7800 XT, 16 GB RAM):

1. **Correct placement for Qwen4's 10.7 GiB per-layer table.** LM Studio's
   generic loader leaves `per_layer_token_embd` to default placement;
   TITAN pins it to CPU + `--lazy-mode on` so it never eats VRAM or RAM.
   Measured failure mode without this: server dies/thrashes at 102k.
2. **Tuned expert residency.** `-ncmoe 22` (22 of 41 MoE layers on CPU) is the
   measured sweet spot at 102k/q4_0 (13.83 GiB). A generic "offload all"
   spills past 14.5 GiB; "offload none" starves prefill.
3. **Full expert warming.** TITAN pages all 10.57 GiB of CPU experts into the
   OS cache after every load (~10â€“20 s). Measured: first-request pp
   139 â†’ **289**, decode 27 â†’ **58â€“69 tok/s**. LM Studio loads cold.
4. **MTP + backend sampling on.** Built-in draft-MTP (`d3`) + GPU sampling
   (`-bs`) = **+18% mean tg** over the same config without `-bs`
   (61.9 vs 52.3), acceptance 67â€“99% depending on workload.
5. **No RAM hoarding.** `--cache-ram 0` (default is 8 GiB!) plus orphan-process
   hygiene (an orphan alone collapsed pp 290 â†’ 50). LM Studio does neither.
6. **Measured, not guessed.** 246 benchmark runs across 7 suites with median
   gates before anything became default â€” including rejected variants
   (d2, tb16, ub1024-at-ncmoe22) kept in the data so you can see *why*.

Honest limits: MTP acceptance is workload-dependent (free-form prose can drop
to ~40%, erasing the gain); `-ub 1024` prefill (494 pp) costs +0.34 GiB and
needs ncmoe23 to stay in budget; 256k+MTP is still unproven. LM Studio remains
nicer for one-click model browsing â€” TITAN wins on speed, context, and proof.

### Charts (measured, medians)

![Prefill speed by profile](docs/assets/pp-by-profile.svg)

![Decode speed by profile](docs/assets/tg-by-profile.svg)

![Prefill vs decode scaling with context](docs/assets/context-scaling.svg)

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

## Quick start

`powershell
# 1) Put Qwen4-35B-A3B UD-Q4_K_M (split GGUF) in models/titan/ and select it
#    on the Models page (or drop llama-server from vendor/llama.cpp/b13016).
# 2) Run the gateway (defaults already carry the tuned profile + auto-warm):
python titan.py serve --host 127.0.0.1 --port 1234
# 3) Open http://127.0.0.1:1234  ->  Models -> Load model
`

Hardware this was tuned on: RX 7800 XT 16 GB, Ryzen 7 8700F, 16 GB DDR5.
See **[REPRODUCE.md](REPRODUCE.md)** for every flag, gate, and raw result.
