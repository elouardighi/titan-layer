# TITAN ENGINE — v1.0.1 plan + custom-engine roadmap

## Honest physics first (read this before believing any "10x" claim)

Qwen4-35B-A3B decode is **memory-bandwidth bound**: every generated token must
stream the active weights (MoE: ~3B active params/token from a 35B model)
through VRAM/PCIe/RAM. On an RX 7800 XT (~624 GB/s GDDR6) the ceiling is set by
bytes/token, not by who wrote the loop. llama.cpp + Vulkan is already a
mature, fused-kernel engine; a from-scratch engine on the same hardware and
same weights **cannot honestly be 10× faster** at decode. Anyone claiming that
is comparing different contexts, different quants, cached vs cold prompts,
or batched throughput vs single-stream latency.

What *can* be won, measurably:

| lever | realistic gain | evidence |
|---|---|---|
| ubatch 1024 prefill (already found) | pp 298 → **491** (+65%) | N=3 verified |
| Warm-state honesty (expert page-in) | first-req pp 139 → **289** | measured |
| Backend sampling (`-bs`) | tg **+18%** (52.3 → 61.9) | N=3 verified |
| MoE expert cache in VRAM hot set | decode +0–30% (workload-dependent) | untested — test first |
| Continuous batching (multi-slot) | **10× aggregate** tok/s at 32 slots (throughput, not latency) | real, different metric |
| Speculative/MTP tuning per workload | tg +10–90% (acceptance-bound) | measured 37–99% acc |
| Custom Vulkan kernels for this exact graph | +5–20% over generic ggml paths | research project |

**The honest "10x" is aggregate throughput via batching** (32 concurrent
streams × ~50 tok/s each ≈ 1600 tok/s system-wide), which llama.cpp already
supports. Single-stream 10× on identical hardware/weights is not achievable.

## v1.0.1 — Electron shell (packaging, not speed)

Goal: one double-click desktop app. The engine stays llama.cpp underneath;
Electron only hosts the existing `web/` UI and supervises the Python gateway.

Scope:
1. New clean `electron/` shell (discard the HyperCore leftovers at repo root):
   - `main` spawns the gateway (`titan.py serve` or the PyInstaller exe),
     waits on `:1234` health, opens a frameless window on the dashboard.
   - Tray icon (existing `assets/titan-tray.png`), close-to-tray option.
   - Single-instance lock; quit terminates gateway + llama-server (no orphans).
2. Rebrand: name TITAN LAYER, appId `com.titanlayer.app`, icon `assets/titan-layer.ico`.
3. electron-builder NSIS installer → `TITAN-LAYER-Setup-1.0.1.exe`.
4. Ship `vendor/llama.cpp/b13016` + `models/` *outside* the installer
   (first-run model download via the existing Models UI).

Acceptance: fresh Windows user installs, launches, downloads Qwen4,
loads default profile, chats — zero terminal windows required.

## TITAN ENGINE — custom runtime (research track, gated by measurements)

Do not rewrite blind. Each stage must beat the llama.cpp baseline on the
32k test suite (below) before it replaces anything.

- **Phase 0 — Baseline harness (now):** frozen 32k suite; every experiment
  reports pp/tg/TTFT/VRAM/pages-in vs CAND4 default.
- **Phase 1 — Expert hot-cache:** `--moe-cache-mib` A/B at 32k (skipped
  before on 16GB-RAM duplication fears — now measured, with page-fault logging).
  Files: `scripts/ab_sweep` pattern, new `scripts/engine_ab.py`.
- **Phase 2 — Batched-throughput mode:** `--parallel 32` + continuous batching
  benchmark (aggregate tok/s at 8/16/32 slots). This is the legitimate "10x".
- **Phase 3 — Custom kernels (only if Phases 1–2 leave headroom):**
  Vulkan compute shaders for the Qwen4 hybrid (SSM + attention) graph,
  fused MoE gather/scatter, pinned expert buffers. Prototype behind a flag;
  promote only on measured wins at 32k, then re-verify at 102k/256k.

## 32k gate suite (the arbiter for every claim)

Config: ctx 32768 · q4_0 · ncmoe 21–22 · MTP d3 · ub 512 · `-bs` · t8/tb8 · full warm.
Cells: retrieval1/2 (8k), JSON + prose (2k/400) — 3 passes, medians.
Baseline to beat (main matrix): tg **61.0** (q8_0 d3), pp ~260 (q4_0 off).
Promotion rule: median tg ≥ baseline with zero pp/VRAM regression, or
aggregate-throughput win ≥2× at equal per-stream latency.
