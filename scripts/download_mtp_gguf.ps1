#!/usr/bin/env pwsh
# Download Qwen3.5-35B-A3B MTP Q4_K_M (single file, 22GB).
# Uses curl.exe so progress can be measured live from bytes on disk.

$ErrorActionPreference = "Stop"

$auto = ($env:TITAN_AUTO -eq '1')

$targetDir = Join-Path $PSScriptRoot "..\models\titan"
$targetDir = [System.IO.Path]::GetFullPath($targetDir)
if (-not (Test-Path $targetDir)) { New-Item -ItemType Directory -Path $targetDir -Force | Out-Null }

$base = "https://huggingface.co/unsloth/Qwen3.5-35B-A3B-MTP-GGUF/resolve/main"
$files = @(
    @{ Name = "Qwen3.5-35B-A3B-MTP-Q4_K_M.gguf"; Url = "$base/Qwen3.5-35B-A3B-MTP-Q4_K_M.gguf" }
)

$totalNeededGB = 23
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
    & $curl -L --fail --retry 5 --retry-delay 3 -C - -o $path $f.Url
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  curl failed with exit code $LASTEXITCODE" -ForegroundColor Red
        exit 1
    }
    $gb = [math]::Round((Get-Item $path).Length / 1GB, 2)
    Write-Host "  done: $gb GB" -ForegroundColor Green
}

Write-Host "Qwen3.5-35B-A3B MTP download complete." -ForegroundColor Green
exit 0
