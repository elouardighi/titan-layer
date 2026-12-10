# TITAN LAYER - Qwen4-35B-A3B benchmark report

- Model: `qwen3.5-35b-a3b-q4_k_m.gguf`
- Generated: 2026-12-09 02:04:04
- VRAM cap: 14.5 GiB | RAM cap: 14.5 GiB
- Runs measured: 4 | profile: quick

## Recommended configuration

- **Context: 3,072 tokens**
- **KV cache: q4_0**
- **MTP: off**
- **Prefill (pp): 63.6 tok/s**
- **Generation (tg): 34.4 tok/s**
- VRAM peak: 10.16 GiB | RAM peak: 15.29 GiB
- Stability: PASS | needle: 3/3

## Context ladder (q8_0, MTP off, cold)

| ctx | pp tok/s | TTFT ms | tg tok/s | VRAM GiB | RAM GiB | needle | stability |
|---:|---:|---:|---:|---:|---:|:---:|:---:|
| 3,072 | 62.0 | 44778 | 33.0 | 10.18 | 15.28 | 0/3 | CHECK_FAIL |
| 3,072 | 63.6 | 43627 | 34.4 | 10.16 | 15.29 | 3/3 | PASS |
| 4,096 | 75.3 | 49088 | 32.7 | 10.19 | 15.16 | 0/3 | CHECK_FAIL |
| 4,096 | 81.9 | 45105 | 31.8 | 10.17 | 15.32 | 0/3 | CHECK_FAIL |

## KV cache comparison (top contexts)

| ctx | kv | pp tok/s | tg tok/s | VRAM GiB | stability |
|---:|:---:|---:|---:|---:|:---:|

## MTP speculative decoding

| ctx | workload | mtp | accept % | tg tok/s | speedup | VRAM GiB | stability |
|---:|:---:|:---:|---:|---:|---:|---:|:---:|

## Residency A/B/C (ctx 102,400, q8_0, MTP off)

| residency | warm GiB | tg tok/s | disk MB/s | pages in/s | stability |
|:---:|---:|---:|---:|---:|:---:|

## Recommendations by target context

- **3,072**: q4_0, MTP off, ncmoe=23 -> pp 64 tok/s, tg 34.4 tok/s, VRAM 10.16 GiB

## Notes

- `pp` is llama.cpp prompt processing tok/s; `tg` is generation tok/s.
- Cold runs cannot fully evict Windows standby memory; treat A as 'cold-ish'.
- Engram (`.ple_*`) tensors are pinned to L3 (NVMe); MTP (`nextn`) to L1 (VRAM).
- L1 expert cache hit is reported as L1 expert residency (no runtime hit counter exists).
- MTP acceptance is read from llama.cpp timings when the build reports it.
