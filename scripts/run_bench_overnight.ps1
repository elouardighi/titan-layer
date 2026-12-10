# TITAN LAYER - unattended overnight benchmark runner
#
# Waits for both Qwen4 shards to finish downloading, then runs the real
# benchmark matrix and writes the report.  Resume-safe: re-running this script
# continues where the previous attempt stopped (data\bench\benchmark_runs.jsonl).
#
# Launch detached from another shell with:
#   Start-Process powershell -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File','"<this>"') -WindowStyle Hidden
$ErrorActionPreference = "Continue"
$root = "C:\Users\SAKISAKI\TITAN AI MODUL"
Set-Location $root
$out = Join-Path $root "data\bench"
New-Item -ItemType Directory -Force -Path $out | Out-Null
$console = Join-Path $out "console.log"
$watch = Join-Path $out "watchdog.log"
$done = Join-Path $out "AUTO_DONE.txt"
$failed = Join-Path $out "AUTO_FAILED.txt"
$py = (Get-Command python).Source

$benchArgs = @(
  "scripts\bench_matrix.py",
  "--wait-for-model",
  "--profile", "everything",
  "--out", $out,
  "--contexts", "32768,51200,102400,153600,204800,256000",
  "--vram-cap-gib", "14.5",
  "--ram-cap-gib", "14.5",
  "--fit-target-gib", "13.9",
  "--budget-s", "432000",
  "--max-wait-s", "86400",
  "--port", "1235"
)

"[$(Get-Date -Format o)] runner start; python=$py" | Add-Content $watch
Remove-Item $failed -ErrorAction SilentlyContinue

for ($attempt = 1; $attempt -le 20; $attempt++) {
  if (Test-Path $done) { break }
  # a retry is a new attempt: clear the previous attempt's failure marker,
  # otherwise the phone page keeps reporting FAILED for the whole retry.
  Remove-Item $failed -ErrorAction SilentlyContinue
  "[$(Get-Date -Format o)] attempt $attempt" | Add-Content $watch
  "[$(Get-Date -Format o)] ===== attempt $attempt =====" | Add-Content $console
  & $py @benchArgs *>> $console
  $rc = $LASTEXITCODE
  "[$(Get-Date -Format o)] attempt $attempt exit rc=$rc" | Add-Content $watch
  if (Test-Path $done) { break }
  if ($rc -eq 0) { break }
  Start-Sleep -Seconds 120
}

if (Test-Path $done) {
  "[$(Get-Date -Format o)] runner finished OK" | Add-Content $watch
} else {
  "[$(Get-Date -Format o)] runner gave up" | Add-Content $watch
  if (-not (Test-Path $failed)) {
    "runner exited without AUTO_DONE.txt" | Set-Content $failed
  }
}
