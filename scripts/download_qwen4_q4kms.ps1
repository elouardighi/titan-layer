#!/usr/bin/env pwsh
# Download Qwen4-35B-A3B-UD-Q4_K_M (best balance for 16GB VRAM)
# MTP layers are built into every Qwen4 quant - no grafting needed.
# Uses curl.exe so progress can be measured live from bytes on disk.

$ErrorActionPreference = "Stop"

$auto = ($env:TITAN_AUTO -eq '1')

$targetDir = Join-Path $PSScriptRoot "..\models\titan"
$targetDir = [System.IO.Path]::GetFullPath($targetDir)
if (-not (Test-Path $targetDir)) { New-Item -ItemType Directory -Path $targetDir -Force | Out-Null }

$base = "https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/resolve/main/UD-Q4_K_M"
$files = @(
    @{ Name = "Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf"; Url = "$base/Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf" },
    @{ Name = "Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf"; Url = "$base/Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf" }
)

$totalNeededGB = 36
$freeGB = [math]::Round((Get-PSDrive C).Free / 1GB, 1)
if ($freeGB -lt $totalNeededGB) {
    Write-Host "WARNING: only $freeGB GB free on C:, need ~$totalNeededGB GB" -ForegroundColor Yellow
    if (-not $auto) {
        $c = Read-Host "Continue? (y/n)"
        if ($c -ne 'y') { exit 1 }
    }
}

$curl = (Get-Command curl.exe -ErrorAction SilentlyContinue).Source
if (-not $curl) { $curl = "curl.exe" }

foreach ($f in $files) {
    $path = Join-Path $targetDir $f.Name
    Write-Host "Downloading $($f.Name)" -ForegroundColor Cyan
    # -C - resumes an interrupted transfer; --retry is resilient to flaky links.
    & $curl -L --fail --retry 5 --retry-delay 3 -C - -o $path $f.Url
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  curl failed with exit code $LASTEXITCODE" -ForegroundColor Red
        exit 1
    }
    $gb = [math]::Round((Get-Item $path).Length / 1GB, 2)
    Write-Host "  done: $gb GB" -ForegroundColor Green
}

Write-Host "Qwen4-35B-A3B-UD-Q4_K_M download complete." -ForegroundColor Green
exit 0
