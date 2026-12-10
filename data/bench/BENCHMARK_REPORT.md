# TITAN LAYER - Qwen4-35B-A3B benchmark report

- Model: `Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf`
- Generated: 2026-12-09 21:28:47
- VRAM cap: 14.5 GiB | RAM cap: 14.5 GiB
- Runs measured: 67 | profile: everything

## Recommended configuration

- **Context: 102,400 tokens**
- **KV cache: q4_0**
- **MTP: d3**
- **Prefill (pp): 39.7 tok/s**
- **Generation (tg): 61.1 tok/s**
- VRAM peak: 14.07 GiB | RAM peak: 15.13 GiB
- Stability: PASS | needle: 3/3

## Context ladder (q8_0, MTP off, cold)

| ctx | pp tok/s | TTFT ms | tg tok/s | VRAM GiB | RAM GiB | needle | stability |
|---:|---:|---:|---:|---:|---:|:---:|:---:|
| 32,768 | 257.2 | 113987 | 34.6 | 13.81 | 15.22 | 3/3 | PASS |
| 32,768 | 260.0 | 112752 | 34.9 | 13.58 | 15.30 | 3/3 | PASS |
| 51,200 | 264.0 | 173894 | 32.9 | 13.62 | 15.29 | 3/3 | PASS |
| 51,200 | 269.9 | 170065 | 31.9 | 13.73 | 15.17 | 3/3 | PASS |
| 102,400 | 249.5 | 368675 | 31.5 | 13.92 | 15.17 | 3/3 | PASS |
| 102,400 | 256.1 | 359174 | 27.8 | 13.67 | 15.20 | 3/3 | PASS |
| 153,600 | 238.1 | 579994 | 29.8 | 14.21 | 15.29 | 3/3 | PASS |
| 153,600 | 247.5 | 557923 | 27.9 | 13.62 | 15.30 | 3/3 | PASS |
| 204,800 | 218.6 | 842557 | 26.5 | 14.07 | 15.18 | 3/3 | PASS |
| 204,800 | 238.9 | 770779 | 27.2 | 14.04 | 15.25 | 3/3 | PASS |
| 256,000 | 191.2 | 1204287 | 26.1 | 13.57 | 15.17 | 3/3 | PASS |
| 256,000 | 229.1 | 1004877 | 28.9 | 14.16 | 15.18 | 3/3 | PASS |
| 1,048,576 | 0.0 | 0 | 0.0 | 14.45 | 15.36 | 0/3 | ERROR |

## KV cache comparison (top contexts)

| ctx | kv | pp tok/s | tg tok/s | VRAM GiB | stability |
|---:|:---:|---:|---:|---:|:---:|
| 204,800 | q4_0 | 238.9 | 27.2 | 14.04 | PASS |
| 204,800 | q8_0 | 218.6 | 26.5 | 14.07 | PASS |
| 256,000 | q4_0 | 229.1 | 28.9 | 14.16 | PASS |
| 256,000 | q8_0 | 191.2 | 26.1 | 13.57 | PASS |
| 1,048,576 | q8_0 | 0.0 | 0.0 | 14.45 | ERROR |

## MTP speculative decoding

| ctx | workload | mtp | accept % | tg tok/s | speedup | VRAM GiB | stability |
|---:|:---:|:---:|---:|---:|---:|---:|:---:|
| 32,768 | json | d2 | 89.3 | 53.8 | 1.56x | 13.78 | PASS |
| 32,768 | json | d2 | 77.3 | 49.4 | 1.43x | 13.56 | PASS |
| 32,768 | json | d3 | 86.0 | 61.0 | 1.77x | 13.78 | PASS |
| 32,768 | json | d3 | 55.3 | 46.1 | 1.34x | 13.56 | PASS |
| 32,768 | json | off | - | 32.7 | 0.95x | 13.80 | PASS |
| 32,768 | json | off | - | 34.4 | 1.00x | 13.58 | PASS |
| 32,768 | prose | d2 | 61.6 | 44.8 | 1.30x | 13.78 | PASS |
| 32,768 | prose | d2 | 55.7 | 44.4 | 1.29x | 13.56 | PASS |
| 32,768 | prose | d3 | 51.9 | 47.2 | 1.38x | 13.79 | PASS |
| 32,768 | prose | d3 | 53.1 | 45.0 | 1.31x | 13.56 | PASS |
| 32,768 | prose | off | - | 32.9 | 0.96x | 13.80 | PASS |
| 32,768 | prose | off | - | 34.4 | 1.00x | 13.58 | PASS |
| 51,200 | json | d2 | 74.8 | 48.6 | 1.44x | 13.71 | PASS |
| 51,200 | json | d2 | 83.3 | 51.5 | 1.53x | 13.82 | PASS |
| 51,200 | json | d3 | 68.7 | 52.7 | 1.57x | 13.71 | PASS |
| 51,200 | json | d3 | 75.9 | 56.4 | 1.68x | 13.82 | PASS |
| 51,200 | json | off | - | 34.4 | 1.02x | 13.62 | PASS |
| 51,200 | json | off | - | 33.7 | 1.00x | 13.73 | PASS |
| 51,200 | prose | d2 | 57.5 | 44.3 | 1.25x | 13.71 | PASS |
| 51,200 | prose | d2 | 75.4 | 52.1 | 1.47x | 13.82 | PASS |
| 51,200 | prose | d3 | 69.4 | 54.2 | 1.53x | 13.71 | PASS |
| 51,200 | prose | d3 | 70.8 | 54.3 | 1.53x | 13.82 | PASS |
| 51,200 | prose | off | - | 34.6 | 0.98x | 13.62 | PASS |
| 51,200 | prose | off | - | 35.4 | 1.00x | 13.73 | PASS |
| 102,400 | json | d2 | 74.6 | 47.2 | 1.43x | 14.31 | PASS |
| 102,400 | json | d2 | 71.3 | 44.7 | 1.35x | 14.07 | PASS |
| 102,400 | json | d3 | 69.4 | 49.2 | 1.49x | 14.31 | PASS |
| 102,400 | json | d3 | 67.1 | 61.1 | 1.85x | 14.07 | PASS |
| 102,400 | json | off | - | 32.4 | 0.98x | 13.92 | PASS |
| 102,400 | json | off | - | 33.1 | 1.00x | 13.67 | PASS |
| 102,400 | prose | d2 | 61.2 | 42.3 | 1.25x | 14.31 | PASS |
| 102,400 | prose | d2 | 71.4 | 44.2 | 1.31x | 14.07 | PASS |
| 102,400 | prose | d3 | 61.0 | 45.5 | 1.34x | 14.31 | PASS |
| 102,400 | prose | d3 | 51.0 | 42.0 | 1.24x | 14.07 | PASS |
| 102,400 | prose | off | - | 32.4 | 0.96x | 13.92 | PASS |
| 102,400 | prose | off | - | 33.8 | 1.00x | 13.67 | PASS |
| 153,600 | json | off | - | 28.2 | 1.00x | 13.95 | PASS |
| 153,600 | prose | off | - | 26.9 | 1.00x | 13.95 | PASS |

## Residency A/B/C (ctx 102,400, q8_0, MTP off)

| residency | warm GiB | tg tok/s | disk MB/s | pages in/s | stability |
|:---:|---:|---:|---:|---:|:---:|

## Recommendations by target context

- **32,768**: q8_0, MTP d3, ncmoe=21 -> pp 43 tok/s, tg 61.0 tok/s, VRAM 13.78 GiB
- **51,200**: q4_0, MTP d3, ncmoe=21 -> pp 43 tok/s, tg 56.4 tok/s, VRAM 13.82 GiB
- **102,400**: q4_0, MTP d3, ncmoe=22 -> pp 40 tok/s, tg 61.1 tok/s, VRAM 14.07 GiB
- **153,600**: q8_0, MTP off, ncmoe=22 -> pp 238 tok/s, tg 29.8 tok/s, VRAM 14.21 GiB
- **204,800**: q4_0, MTP off, ncmoe=21 -> pp 38 tok/s, tg 31.1 tok/s, VRAM 14.04 GiB
- **256,000**: q4_0, MTP off, ncmoe=22 -> pp 229 tok/s, tg 28.9 tok/s, VRAM 14.16 GiB

## Notes

- `pp` is llama.cpp prompt processing tok/s; `tg` is generation tok/s.
- Cold runs cannot fully evict Windows standby memory; treat A as 'cold-ish'.
- Engram (`.ple_*`) tensors are pinned to L3 (NVMe); MTP (`nextn`) to L1 (VRAM).
- L1 expert cache hit is reported as L1 expert residency (no runtime hit counter exists).
- MTP acceptance is read from llama.cpp timings when the build reports it.
