# Phase 1A Phase-0: environment discovery. Read-only. Writes to phase1a/results/environment/
$ErrorActionPreference = "Continue"
$Root = "C:\Users\SAKISAKI\TITAN AI MODUL"
$Out = Join-Path $Root "phase1a\results\environment"
New-Item -ItemType Directory -Force -Path $Out | Out-Null
function Save($name, $text) { $text | Out-File -Encoding utf8 (Join-Path $Out $name); "wrote $name" }

# Source tree state
$src = Join-Path $Root "vendor\llama.cpp-src-b13016"
$git = @()
$git += "HEAD: $(git -C $src rev-parse HEAD 2>&1)"
$git += "describe: $(git -C $src describe --tags 2>&1)"
$git += "branch/status:"
$git += (git -C $src status --porcelain 2>&1)
Save "source.txt" ($git -join "`n")

# Binaries (built + stock) — production vendor untouched, listed only
$bins = @("== built (vendor\build-b13016\bin) ==")
$bins += (Get-ChildItem (Join-Path $Root "vendor\build-b13016\bin") | ForEach-Object { "$($_.Name) $($_.Length)" })
$bins += "== stock production (vendor\llama.cpp\b13016) =="
$bins += (Get-ChildItem (Join-Path $Root "vendor\llama.cpp\b13016") | ForEach-Object { "$($_.Name) $($_.Length)" })
Save "binaries.txt" ($bins -join "`n")

# Compiler + cmake versions (via vcvars for cl banner)
$vcvars = "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
$comp = & cmd.exe /c "call `"$vcvars`" >nul 2>&1 && cl 2>&1 & cmake --version 2>&1"
Save "compiler.txt" ($comp -join "`n")

# Build flags from CMakeCache
$cache = Join-Path $Root "vendor\build-b13016\CMakeCache.txt"
$flags = Select-String -Path $cache -Pattern "CMAKE_BUILD_TYPE|GGML_VULKAN|GGML_NATIVE|CMAKE_GENERATOR:|CMAKE_CXX_FLAGS_RELEASE|GGML_CPU_ALL_VARIANTS|GGML_BACKEND_DL" | ForEach-Object { $_.Line }
Save "build-flags.txt" ($flags -join "`n")

# CPU features via cpuid helper
$cpuidExe = Join-Path $Out "cpuid.exe"
& cmd.exe /c "call `"$vcvars`" >nul 2>&1 && cl /O2 /nologo `"$Root\phase1a\scripts\cpuid.c`" /Fe:`"$cpuidExe`" >nul 2>&1"
if (Test-Path $cpuidExe) { Save "cpuid.txt" ((& $cpuidExe) -join "`n") } else { Save "cpuid.txt" "COMPILE FAILED" }

# Vulkan devices
$vk = & vulkaninfo --summary 2>&1 | Select-Object -First 80
Save "vulkan.txt" ($vk -join "`n")

# GPU driver + system
$gpu = Get-CimInstance Win32_VideoController | Format-List Name, DriverVersion, DriverDate, VideoProcessor | Out-String
$os = Get-CimInstance Win32_OperatingSystem | Format-List Caption, Version, BuildNumber | Out-String
$pow = powercfg /getactivescheme | Out-String
Save "gpu-os.txt" ($gpu + "`n" + $os + "`n" + $pow)

# Model files (exact bytes)
$mf = Get-ChildItem (Join-Path $Root "models\titan\*.gguf") | ForEach-Object { "$($_.Name) bytes=$($_.Length)" }
Save "model.txt" ($mf -join "`n")

"ENVIRONMENT COLLECTION DONE -> $Out"
