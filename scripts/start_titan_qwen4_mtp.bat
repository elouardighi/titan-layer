@echo off
setlocal enabledelayedexpansion

:: TITAN LAYER - Qwen4-35B-A3B MTP Optimized Launch Script
:: Target: Qwen4-35B-A3B-UD-Q4_K_M with built-in MTP
:: Hardware: RX 7800 XT (16GB VRAM) + 16GB DDR5
:: MTP: Built-in (Dec 7 update - 1.5x speedup expected)

echo ============================================================
echo TITAN LAYER - Qwen4-35B-A3B MTP (AMD GPU Optimized)
echo ============================================================
echo.
echo Model: Qwen4-35B-A3B-UD-Q4_K_M
echo MTP: Built-in (no separate download needed)
echo Hardware: RX 7800 XT (16GB VRAM) + 16GB DDR5
echo.

:: Check if Qwen4 GGUF exists
set "GGUF_DIR=models\titan"
set "GGUF_FILE1=%GGUF_DIR%\Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf"
set "GGUF_FILE2=%GGUF_DIR%\Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf"

if not exist "%GGUF_FILE1%" (
    echo ERROR: Qwen4 GGUF file 1 not found!
    echo Download from: https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF
    echo Run: .\scripts\download_qwen4_q4kms.ps1
    pause
    exit /b 1
)

if not exist "%GGUF_FILE2%" (
    echo ERROR: Qwen4 GGUF file 2 not found!
    pause
    exit /b 1
)

echo Files found:
echo   - %GGUF_FILE1%
echo   - %GGUF_FILE2%
echo.

:: Set environment for AMD GPU
:: HIP_VISIBLE_DEVICES=-1 prevents ROCm from interfering with Vulkan
set "HIP_VISIBLE_DEVICES=-1"

echo Launching llama-server with Qwen4-35B-A3B MTP...
echo.
echo Expected performance:
echo   - Decode: 55-70 tok/s (with MTP n=2 or n=3)
echo   - MTP acceptance: 70-85% (mean: 3.07 tokens)
echo   - Speedup: 1.5x over non-MTP
echo.

:: Launch llama-server with Qwen4 and MTP optimized settings
:: NOTE: Qwen4 uses -hf flag for HuggingFace model spec
"%~dp0..\vendor\llama.cpp\b13016\llama-server.exe" ^
  -hf "unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_M" ^
  --host 127.0.0.1 ^
  --port 1235 ^
  -c 32768 ^
  -b 1024 ^
  -ub 256 ^
  -t 8 ^
  --threads-batch 8 ^
  -np 1 ^
  --parallel 1 ^
  --spec-type draft-mtp ^
  --spec-draft-n-max 3 ^
  --cache-type-k q8_0 ^
  --cache-type-v q8_0 ^
  --flash-attn ^
  --jinja ^
  --metrics ^
  --slots ^
  --no-webui ^
  -lv 3 ^
  --fit off ^
  --temp 0.7 ^
  --top-p 0.80 ^
  --top-k 20 ^
  --reasoning-effort high ^
  2^&1 | findstr /V /C:"llama.cpp" /C:"[Vulkan]"

pause
