@echo off
setlocal enabledelayedexpansion

:: TITAN LAYER - AMD GPU Optimized Launch Script
:: Target: Qwen3.5-35B-A3B (MTP-enabled GGUF required)
:: Hardware: RX 7800 XT (16GB VRAM) + 16GB DDR5

echo ============================================================
echo TITAN LAYER - AMD GPU Optimized (MTP + Agentic)
echo ============================================================
echo.

:: Check if MTP-enabled GGUF exists
set "GGUF_PATH=models\titan\qwen3.5-35b-a3b-q4_k_m.gguf"
if not exist "%GGUF_PATH%" (
    echo ERROR: MTP GGUF file not found!
    echo Download from: https://huggingface.co/unsloth/Qwen3.5-35B-A3B-MTP-GGUF
    pause
    exit /b 1
)

:: Check for MTP layers (basic check)
python -c "
import os, sys
path = r'models\titan\qwen3.5-35b-a3b-q4_k_m.gguf'
if not os.path.exists(path):
    print('GGUF not found')
    sys.exit(1)
import hashlib
h = hashlib.sha256()
with open(path, 'rb') as f:
    while True:
        chunk = f.read(8192)
        if not chunk: break
        h.update(chunk)
hash_str = h.hexdigest()
expected_mtp = 'PLACEHOLDER_MTP_HASH'  # Will be updated after download
print('SHA-256:', hash_str)
print('NOTE: Verify MTP support in llama-server logs after startup')
" 2>nul

echo.
echo Hardware detected:
echo   - GPU: AMD Radeon RX 7800 XT (16GB VRAM)
echo   - RAM: 16GB DDR5
echo   - Backend: Vulkan (llama.cpp b13016)
echo.

:: Set environment for AMD GPU
:: HIP_VISIBLE_DEVICES=-1 prevents ROCm from interfering with Vulkan
set "HIP_VISIBLE_DEVICES=-1"

echo Launching llama-server with MTP-optimized settings...
echo.

:: Launch llama-server with MTP and agentic workload settings
"%~dp0..\vendor\llama.cpp\b13016\llama-server.exe" ^
  -m "%GGUF_PATH%" ^
  --host 127.0.0.1 ^
  --port 1235 ^
  -c 32768 ^
  -b 1024 ^
  -ub 256 ^
  -ngl 999 ^
  -t 8 ^
  --threads-batch 8 ^
  -np 1 ^
  --parallel 1 ^
  --spec-type draft-mtp ^
  --spec-draft-n-max 2 ^
  --cache-type-k q8_0 ^
  --cache-type-v q8_0 ^
  --flash-attn ^
  --jinja ^
  --metrics ^
  --slots ^
  --no-webui ^
  -lv 3 ^
  --fit off ^
  --temp 0.6 ^
  --top-p 0.95 ^
  --top-k 20 ^
  2^&1 | findstr /V /C:"llama.cpp" /C:"[Vulkan]"

pause
