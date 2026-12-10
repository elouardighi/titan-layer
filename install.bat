@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"
title TITAN LAYER - installer

echo ============================================================
echo   TITAN LAYER - installation
echo ============================================================
echo.

echo [1/5] Python dependencies
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt || goto :fail

echo [2/5] llama.cpp Vulkan runtime
if exist "vendor\llama.cpp\b13016\llama-server.exe" (
  echo     already present
) else (
  echo     downloading official ggml-org build b13016 ^(Vulkan, Windows x64^)
  powershell -NoProfile -Command "$ProgressPreference='SilentlyContinue'; Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/ggml-org/llama.cpp/releases/download/b13016/llama-b13016-bin-win-vulkan-x64.zip' -OutFile '$env:TEMP\llama-vulkan.zip'; New-Item -ItemType Directory -Force -Path 'vendor\llama.cpp\b13016' | Out-Null; Expand-Archive -Force -Path '$env:TEMP\llama-vulkan.zip' -DestinationPath 'vendor\llama.cpp\b13016'" || goto :fail
)

echo [3/5] Dashboard build
if exist "web\dist\index.html" (
  echo     already built
) else (
  pushd web
  call npm install --no-audit --no-fund || (popd & goto :fail)
  call npm run build || (popd & goto :fail)
  popd
)

echo [4/5] Model files
if exist "models\titan\qwen3.5-35b-a3b-q4_k_m.gguf" (
  echo     official Q4_K_M GGUF present
) else (
  echo     Downloading the official Qwen3.5-35B-A3B Q4_K_M ^(22 GB^). This takes 30-60 minutes.
  python tools\dl_url.py --url "https://huggingface.co/unsloth/Qwen3.5-35B-A3B-GGUF/resolve/main/Qwen3.5-35B-A3B-Q4_K_M.gguf" --out "models\titan\qwen3.5-35b-a3b-q4_k_m.gguf" --size 22016023168 --sha256 3b46d1066bc91cc2d613e3bc22ce691dd77e6f0d33c9060690d24ce6de494375 --jobs 3 || goto :fail
)

echo [5/5] Validate the model
python tools\inspect_gguf.py "models\titan\qwen3.5-35b-a3b-q4_k_m.gguf" --out "models\titan\qwen3.5-35b-a3b-q4_k_m.arch.json" || goto :fail

echo.
echo Installation complete.
echo Start the application with:  start.bat   (or TITAN LAYER.exe)
echo.
echo Optional: the requested LemonSlice repository can be downloaded and inspected with
echo   python tools\download_model.py --dest models\lemonslice
echo   python tools\verify_model.py
echo It is structurally valid but its published payload is not the model (see docs\FINAL_REPORT.md).
pause
exit /b 0

:fail
echo.
echo Installation failed. Review the message above.
pause
exit /b 1
