# ISTA NC9 256K needle gate chain (Phase 4Q): waits for restore/bench python to finish,
# stops CAND4, runs ista_needle256k.py (CTX=256000, ~250k prompt codes at 10/50/90% x2),
# then reloads CAND4. Logs to phase4q\ISTA-NEEDLE256-CHAIN-LOG.md.
$ErrorActionPreference = "Continue"
$ROOT = "C:\Users\SAKISAKI\TITAN AI MODUL"
$LOG = "$ROOT\phase4q\ISTA-NEEDLE256-CHAIN-LOG.md"
$PY = "C:\Users\SAKISAKI\AppData\Local\Programs\Python\Python312\python.exe"
function Log($m) { $line = "[$(Get-Date -Format 'HH:mm:ss')] $m"; $line | Tee-Object -FilePath $LOG -Append }
function Restore-Cand4 {
    Log "Reloading CAND4 (production)..."
    $rs = "$env:LOCALAPPDATA\Temp\opencode\restore_cand4d.py"
    if (Test-Path $rs) { & $PY $rs *>> $LOG } else { Log "restore script missing!" }
    Log "CAND4 reload attempted"
}
function Stop-Cand4 {
    try { Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:1234/api/engine/stop" -TimeoutSec 30 | Out-Null; Log "gateway engine stop sent" } catch { Log "gateway stop err: $($_.Exception.Message)" }
    Start-Sleep 4
    $still = Get-Process llama-server -ErrorAction SilentlyContinue
    if ($still) { $still | Stop-Process -Force; Log "killed leftover llama-server: $(($still | ForEach-Object { $_.Id }) -join ',')" }
    Start-Sleep 3
}

Log "=== ISTA needle256k chain watcher started (pid $PID) ==="
Log "Waiting for restore/bench python processes to finish (GPU single-tenant)..."
$deadline = (Get-Date).AddHours(2)
$pollI = 0
while ((Get-Date) -lt $deadline) {
    $busy = Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='powershell.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like "*restore_cand4*" -or $_.CommandLine -like "*bench_ista*" -or $_.CommandLine -like "*phase0_ad*" }
    if (-not $busy) { break }
    $pollI++
    if ($pollI % 10 -eq 1) { Log "still waiting: $(($busy | ForEach-Object { $_.ProcessId }) -join ',')" }
    Start-Sleep 20
}
if ($busy) { Log "TIMEOUT waiting - exiting untouched"; exit 0 }
Start-Sleep 5
Log "GPU free. Stopping CAND4 for ISTA 256K needle gate."
Stop-Cand4

$jsonl = "$ROOT\phase4q\results\bench_ista_needle256k.jsonl"
if (-not (Test-Path $jsonl)) { New-Item -ItemType File -Force $jsonl | Out-Null; Log "placeholder bench_ista_needle256k.jsonl created" }

Remove-Item Env:GGML_VK_DISABLE_MMVQ -ErrorAction SilentlyContinue
$env:IQ3_CTX = "256000"
Log "=== ISTA needle256k starting: NC9 ub1024 d3 CTX=256000, ~250k prompt x2 (ista_needle256k.py) ==="
& $PY "$ROOT\phase4q\scripts\ista_needle256k.py" *>> $LOG
Log "ista_needle256k exit=$LASTEXITCODE"
Remove-Item Env:IQ3_CTX -ErrorAction SilentlyContinue

Restore-Cand4
Log "=== ISTA NEEDLE256 CHAIN DONE. Summary: phase4q\results\bench_ista_needle256k_summary.txt ==="
