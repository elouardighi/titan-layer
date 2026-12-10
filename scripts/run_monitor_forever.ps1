# TITAN LAYER - keep the phone monitor alive no matter what
$ErrorActionPreference = "Continue"
$root = "C:\Users\SAKISAKI\TITAN AI MODUL"
Set-Location $root
$out = Join-Path $root "data\bench"
New-Item -ItemType Directory -Force -Path $out | Out-Null
$py = (Get-Command python).Source
$log = Join-Path $out "monitor.console.log"
$sup = Join-Path $out "monitor.supervisor.log"

"[$(Get-Date -Format o)] supervisor start" | Add-Content $sup
while ($true) {
  "[$(Get-Date -Format o)] starting monitor" | Add-Content $sup
  & $py "scripts\bench_monitor.py" --port 8787 *>> $log
  $rc = $LASTEXITCODE
  "[$(Get-Date -Format o)] monitor exit rc=$rc; restarting in 3s" | Add-Content $sup
  Start-Sleep -Seconds 3
}
