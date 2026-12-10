# MTP Speculative Decoding Setup Guide for Qwen3.5-35B-A3B

## ⚠️ CRITICAL: Your Current GGUF Does NOT Support MTP

**Current model:** `qwen3.5-35b-a3b-q4_k_m.gguf`  
**SHA-256:** `3b46d1066bc91cc2d613e3bc22ce691dd77e6f0d33c9060690d24ce6de494375`  
**Status:** STANDARD Q4_K_M (NO MTP LAYERS)

MTP (Multi-Token Prediction) requires special GGUF builds with `nextn` / `mtp` layers. Your current file was downloaded from the standard `unsloth/Qwen3.5-35B-A3B-GGUF` repository, which strips these layers.

---

## Step 1: Download MTP-Enabled GGUF

### Option A: Official Unsloth MTP Build (Recommended)
```powershell
# Download from Hugging Face
cd models\titan
Invoke-WebRequest -Uri "https://huggingface.co/unsloth/Qwen3.5-35B-A3B-MTP-GGUF/resolve/main/Qwen3.5-35B-A3B-MTP-Q4_K_M.gguf" -OutFile "qwen3.5-35b-a3b-mtp-q4_k_m.gguf"
```

**Expected size:** ~20.5 GB  
**SHA-256:** Will be different from current file

### Option B: Search for MTP Builds
- `Qwen3.5-35B-A3B-MTP-Q4_K_M.gguf`
- `Qwen4-35B-A3B-MTP-Q4_K_M.gguf` (if available)

Verify MTP support after download by checking for `n_mtp_layers` in metadata.

---

## Step 2: AMD GPU Backend Selection

Your system has **both ROCm and Vulkan** available. For MTP to work correctly on AMD:

### Recommended: Vulkan Backend
```powershell
# Set HIP_VISIBLE_DEVICES=-1 to prevent ROCm interference
set HIP_VISIBLE_DEVICES=-1
```

**Why:** Qwen3.5's "Gated Delta Net" layers can cause device mismatches if ROCm auto-detects while you're running Vulkan. This silently disables MTP.

### Alternative: ROCm Backend (if Vulkan OOMs)
```powershell
# Only if Vulkan fails
set HIP_VISIBLE_DEVICES=0
```

---

## Step 3: Optimized Launch Script

Use the provided `scripts/start_titan_mtp.bat`:

```batch
@echo off
set HIP_VISIBLE_DEVICES=-1

vendor\llama.cpp\b13016\llama-server.exe `
  -m "models\titan\qwen3.5-35b-a3b-mtp-q4_k_m.gguf" `
  --host 127.0.0.1 --port 1235 `
  -c 32768 -b 1024 -ub 256 `
  -ngl 999 `
  -t 8 --threads-batch 8 `
  -np 1 --parallel 1 `
  --spec-type draft-mtp `
  --spec-draft-n-max 2 `
  --cache-type-k q8_0 --cache-type-v q8_0 `
  --flash-attn --jinja `
  --metrics --slots --no-webui `
  -lv 3 --fit off `
  --temp 0.6 --top-p 0.95 --top-k 20
```

### Key Flags Explained:

| Flag | Value | Purpose |
|------|-------|---------|
| `-ngl 999` | All layers GPU | Maximize VRAM usage for speed |
| `--parallel 1` | 1 | **MANDATORY**: MTP disabled if >1 |
| `--spec-type draft-mtp` | draft-mtp | Enable MTP speculative decoding |
| `--spec-draft-n-max 2` | 2 | Draft 2 tokens per step (tuned for RX 7800 XT) |
| `--flash-attn` | on | Faster attention on AMD |
| `--cache-type-k/v q8_0` | q8_0 | High precision KV cache (use q4_0 if OOM) |
| `-c 32768` | 32K | Context size (adjust to 16K if VRAM tight) |

---

## Step 4: Benchmark MTP Performance

After launching with MTP-enabled GGUF:

```powershell
# Run benchmark suite
cd scripts
python bench_mtp.py
```

This tests:
- **draft-n-max=1, 2, 3** (finds optimal draft rate)
- **Cooking (JSON)**, **Coding (Python)**, **Long Context** prompts
- Measures: prefill tok/s, decode tok/s, MTP acceptance rate

### Expected Results (RX 7800 XT + 16GB RAM):

| Config | Prefill | Decode | MTP Rate | Notes |
|--------|---------|--------|----------|-------|
| Standard (no MTP) | 400-600 | 35-45 | - | Baseline |
| MTP n=1 | 380-550 | 45-55 | 60-70% | Slight speedup |
| MTP n=2 | 350-500 | **55-70** | **70-85%** | **Best for RX 7800 XT** |
| MTP n=3 | 320-480 | 50-65 | 65-80% | Diminishing returns |

**Goal:** Achieve **55+ tok/s** with **70%+ MTP acceptance rate**

---

## Step 5: Tuning for Your Hardware

If you experience **OOM errors** or **slow performance**:

### VRAM Tight (< 16GB used):
```powershell
-c 16384                    # Reduce context
--cache-type-k q4_0        # Lower KV precision
--cache-type-v q4_0
```

### OOM at `-ngl 999`:
```powershell
-ncmoe 12                   # Move 12 expert blocks to CPU
-ngl 987                    # Keep attention/shared layers on GPU
```

### ROCm vs Vulkan Test:
```powershell
# Test Vulkan (current)
set HIP_VISIBLE_DEVICES=-1
.\start_titan_mtp.bat

# Test ROCm
set HIP_VISIBLE_DEVICES=0
.\start_titan_mtp.bat
```

Compare logs for:
- `MTP layers: N` (should be >0)
- `draft acceptance rate` (higher = better)
- `decode_tps` (tokens/second)

---

## Step 6: Verify MTP is Active

Check llama-server logs after startup:

```powershell
Get-Content data\logs\gateway.err.log -Tail 50 | Select-String "MTP|nextn|draft"
```

**Expected output:**
```
MTP layers: 8 (or similar >0)
Drafting 2 tokens per step
Speculative decoding active
```

If you see **0 MTP layers**, your GGUF doesn't support MTP. Re-download from Option A above.

---

## Quick Start Command

Once you have the MTP GGUF:

```powershell
cd C:\Users\SAKISAKI\TITAN AI MODUL

# Stop current engine
Get-Process llama-server | Stop-Process -Force

# Set environment
set HIP_VISIBLE_DEVICES=-1

# Launch with MTP
vendor\llama.cpp\b12016\llama-server.exe `
  -m "models\titan\qwen3.5-35b-a3b-mtp-q4_k_m.gguf" `
  --port 1235 -c 32768 -b 1024 -ub 256 `
  -ngl 999 -t 8 -np 1 --parallel 1 `
  --spec-type draft-mtp --spec-draft-n-max 2 `
  --flash-attn --jinja --metrics `
  --cache-type-k q8_0 --cache-type-v q8_0 `
  --temp 0.6 --top-p 0.95 --top-k 20

# In another terminal, run benchmarks
cd scripts
python bench_mtp.py
```

---

## Troubleshooting

### "MTP layers: 0"
- **Cause:** GGUF doesn't have MTP layers
- **Fix:** Download `Qwen3.5-35B-A3B-MTP-Q4_K_M.gguf` from unsloth

### "CUDA out of memory" (Vulkan)
- **Cause:** VRAM exceeded with `-ngl 999`
- **Fix:** Use `-ncmoe 12 -ngl 987`

### "Parallel > 1 disables MTP"
- **Cause:** `--parallel` flag > 1
- **Fix:** Set `--parallel 1`

### Slow MTP acceptance rate (<50%)
- **Cause:** draft-n-max too high for your hardware
- **Fix:** Reduce `--spec-draft-n-max` to 1

---

## Next Steps

1. ✅ Download MTP-enabled GGUF
2. ✅ Run `start_titan_mtp.bat`
3. ✅ Run `bench_mtp.py` to find optimal `draft-n-max`
4. ✅ Update `titan-config.json` with winning config
5. ✅ Use in production with agentic workloads

**Questions?** Check llama-server logs or run `bench_mtp.py` with `--verbose` flag.
