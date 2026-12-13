# Phase 0 chain (Phase 4Q): waits for ISTA loadtest + CAND4 restore to finish, then
# stops CAND4 and runs AD-IQ2_XS nc13-1024 A/Bs via phase0_ad.py:
#   run 1 baseline (MMVQ on, d3+d1) -> run 2 GGML_VK_DISABLE_MMVQ=1 (d3+d1)
# then reloads CAND4. Logs to phase4q\PHASE0-CHAIN-LOG.md; rows/summaries in phase4q\results\.
$ErrorActionPreference = "Continue"
$ROOT = "C:\Users\SAKISAKI\TITAN AI MODUL"
$LOG = "$ROOT\phase4q\PHASE0-CHAIN-LOG.md"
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

Log "=== Phase0 chain watcher started (pid $PID) ==="
Log "Waiting for ISTA loadtest chain + CAND4 restore to finish (GPU is single-tenant)..."
$deadline = (Get-Date).AddHours(2)
$pollI = 0
while ((Get-Date) -lt $deadline) {
    $busy = Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='powershell.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like "*ista_loadtest*" -or $_.CommandLine -like "*restore_cand4*" }
    # self-match guard: our own wrapper cmdline contains phase0_chain, never the patterns above
    if (-not $busy) { break }
    $pollI++
    if ($pollI % 10 -eq 1) { Log "still waiting: $(($busy | ForEach-Object { $_.ProcessId }) -join ',')" }
    Start-Sleep 20
}
if ($busy) { Log "TIMEOUT waiting for loadtest chain - exiting untouched"; exit 0 }
Start-Sleep 5
Log "Loadtest chain done."
try { Get-Content "$ROOT\phase4q\LOADTEST-LOG.md" -Tail 30 | Where-Object { $_ -like "*LOADTEST*" -or $_ -like "*PLE copy*" } | ForEach-Object { Log "LT: $_" } } catch { Log "loadtest log read err: $($_.Exception.Message)" }

Stop-Cand4

Log "=== PHASE0 run 1/2: baseline (MMVQ on) ==="
Remove-Item Env:GGML_VK_DISABLE_MMVQ -ErrorAction SilentlyContinue
$env:PHASE0_TAG = "base"
& $PY "$ROOT\phase4q\scripts\phase0_ad.py" *>> $LOG
Log "phase0 base exit=$LASTEXITCODE"

Log "=== PHASE0 run 2/2: GGML_VK_DISABLE_MMVQ=1 ==="
$env:GGML_VK_DISABLE_MMVQ = "1"
$env:PHASE0_TAG = "nommvq"
& $PY "$ROOT\phase4q\scripts\phase0_ad.py" *>> $LOG
Log "phase0 nommvq exit=$LASTEXITCODE"
Remove-Item Env:GGML_VK_DISABLE_MMVQ -ErrorAction SilentlyContinue

Restore-Cand4
Log "=== PHASE0 CHAIN DONE. Summaries: phase4q\results\bench_phase0ad_base_summary.txt + bench_phase0ad_nommvq_summary.txt ==="
Log "Next: ISTA bench (phase4q\scripts\bench_ista.py ISTA-NC5/9/13/17-1024) if Phase0 shows acceptance recovery path."
