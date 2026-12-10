$ErrorActionPreference = "Continue"
$root = "C:\Users\SAKISAKI\TITAN AI MODUL"
Set-Location $root
$out = Join-Path $root "data\bench\fast_suite"
New-Item -ItemType Directory -Force -Path $out | Out-Null
$console = Join-Path $out "watchdog_console.log"
$watch = Join-Path $out "watchdog.log"
$done = Join-Path $out "AUTO_DONE.txt"
$py = (Get-Command python).Source
"[$(Get-Date -Format o)] fast watchdog start python=$py" | Add-Content $watch
Remove-Item $done -ErrorAction SilentlyContinue
for ($attempt = 1; $attempt -le 5; $attempt++) {
  if (Test-Path $done) { break }
  "[$(Get-Date -Format o)] attempt $attempt" | Add-Content $watch
  & $py "scripts\fast_suite.py" *>> $console
  $rc = $LASTEXITCODE
  "[$(Get-Date -Format o)] attempt $attempt exit rc=$rc" | Add-Content $watch
  if ($rc -eq 0) { "done $(Get-Date -Format o)" | Set-Content $done; break }
  Start-Sleep -Seconds 30
}
"[$(Get-Date -Format o)] fast watchdog finished attempts=$attempt" | Add-Content $watch
