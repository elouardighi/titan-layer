# TITAN LAYER - Qwen4-35B-A3B benchmark report

- Model: `qwen3.5-35b-a3b-q4_k_m.gguf`
- Generated: 2026-12-09 02:10:46
- VRAM cap: 14.5 GiB | RAM cap: 14.5 GiB
- Runs measured: 2 | profile: quick

## Recommended configuration

- **Context: 4,096 tokens**
- **KV cache: q4_0**
- **MTP: off**
- **Prefill (pp): 77.6 tok/s**
- **Generation (tg): 35.1 tok/s**
- VRAM peak: 10.16 GiB | RAM peak: 15.31 GiB
- Stability: PASS | needle: 3/3

## Context ladder (q8_0, MTP off, cold)

| ctx | pp tok/s | TTFT ms | tg tok/s | VRAM GiB | RAM GiB | needle | stability |
|---:|---:|---:|---:|---:|---:|:---:|:---:|
| 4,096 | 77.0 | 45534 | 33.5 | 10.19 | 15.36 | 3/3 | PASS |
| 4,096 | 77.6 | 45224 | 35.1 | 10.16 | 15.31 | 3/3 | PASS |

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

- **4,096**: q4_0, MTP off, ncmoe=23 -> pp 78 tok/s, tg 35.1 tok/s, VRAM 10.16 GiB

## Notes

- `pp` is llama.cpp prompt processing tok/s; `tg` is generation tok/s.
- Cold runs cannot fully evict Windows standby memory; treat A as 'cold-ish'.
- Engram (`.ple_*`) tensors are pinned to L3 (NVMe); MTP (`nextn`) to L1 (VRAM).
- L1 expert cache hit is reported as L1 expert residency (no runtime hit counter exists).
- MTP acceptance is read from llama.cpp timings when the build reports it.
