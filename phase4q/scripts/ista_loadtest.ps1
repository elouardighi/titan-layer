# ISTA IQ2_S PLE-copy retry + short load test (Phase 4Q follow-up to aborted q2_chain).
# Copy PLE shard2 to D: alongside ISTA (CAND4 stays loaded during copy), verify size,
# stop CAND4, load ISTA on port 1236 ctx4096, tiny generation, kill, reload CAND4.
$ErrorActionPreference = "Continue"
$ROOT = "C:\Users\SAKISAKI\TITAN AI MODUL"
$LOG = "$ROOT\phase4q\LOADTEST-LOG.md"
$PY = "C:\Users\SAKISAKI\AppData\Local\Programs\Python\Python312\python.exe"
$SERVER = "$ROOT\vendor\llama.cpp\b13016\llama-server.exe"
function Log($m) { $line = "[$(Get-Date -Format 'HH:mm:ss')] $m"; $line | Tee-Object -FilePath $LOG -Append }
function Restore-Cand4 {
    Log "Reloading CAND4 (production)..."
    $rs = "$env:LOCALAPPDATA\Temp\opencode\restore_cand4d.py"
    if (Test-Path $rs) { & $PY $rs *>> $LOG } else { Log "restore script missing!" }
    Log "CAND4 reload attempted"
}

Log "=== ISTA loadtest chain started ==="
$ista = "Qwen4-35B-A3B-GSQ-RCO-IQ2_S-00001-of-00002.gguf"
$pleSrc = "$ROOT\models\titan\Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf"
$pleDst = "D:\models\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-00002-of-00002.gguf"
if (-not (Test-Path "D:\models\$ista")) { Log "ABORT: ISTA shard1 missing on D:"; exit 1 }
if (Test-Path $pleDst) { Remove-Item $pleDst }
Log "Copying PLE shard2 (11.5GB) C:->D: alongside ISTA (D free: $([math]::Round((Get-Volume D).SizeRemaining/1GB,1))GB)..."
try { Copy-Item $pleSrc $pleDst -ErrorAction Stop } catch { Log "PLE copy FAILED: $($_.Exception.Message) - CAND4 untouched"; exit 2 }
$ps = (Get-Item $pleSrc).Length; $pd = (Get-Item $pleDst).Length
Log "PLE copy done src=$ps dst=$pd"
if ($pd -ne $ps) { Log "ABORT: PLE size mismatch - CAND4 untouched"; exit 3 }

try { Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:1234/api/engine/stop" -TimeoutSec 30 | Out-Null; Log "gateway engine stop sent" } catch { Log "gateway stop err: $($_.Exception.Message)" }
Start-Sleep 4
$still = Get-Process llama-server -ErrorAction SilentlyContinue
if ($still) { $still | Stop-Process -Force; Log "killed leftover llama-server: $(($still | ForEach-Object { $_.Id }) -join ',')" }
Start-Sleep 3

$outF = "$ROOT\phase4q\results\ista-loadtest-out.txt"
$errF = "$ROOT\phase4q\results\ista-loadtest-err.txt"
Log "Starting ISTA server port 1236 ctx4096..."
$srv = Start-Process -FilePath $SERVER -ArgumentList @("-m", "D:\models\$ista", "--host", "127.0.0.1", "--port", "1236", "-c", "4096", "-ngl", "99", "-t", "8", "--jinja", "--no-webui", "-lv", "3", "--fit", "off") -PassThru -NoNewWindow -RedirectStandardOutput $outF -RedirectStandardError $errF
$ok = $false
$ltDeadline = (Get-Date).AddMinutes(10)
while ((Get-Date) -lt $ltDeadline) {
    if ($srv.HasExited) { break }
    try {
        $h = Invoke-RestMethod "http://127.0.0.1:1236/health" -TimeoutSec 5
        if ($h.status -eq "ok") { $ok = $true; break }
    } catch { }
    Start-Sleep 10
}
if ($ok) {
    try {
        $body = @{ prompt = "Hello, my name is"; n_predict = 32; temperature = 0.0 } | ConvertTo-Json
        $r = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:1236/completions" -Body $body -ContentType "application/json" -TimeoutSec 300
        Log "LOADTEST PASS - content: $($r.content)"
        Log "LOADTEST timings: $($r.timings | ConvertTo-Json -Compress)"
    } catch { Log "LOADTEST completion err: $($_.Exception.Message)" }
} else {
    Log "LOADTEST FAIL - server not healthy (exited=$($srv.HasExited))"
}
if (-not $srv.HasExited) { Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue }
Start-Sleep 3
if (Test-Path $errF) { Log "--- ista stderr tail ---"; Get-Content $errF -Tail 25 | ForEach-Object { Log "SRV: $_" } }
Restore-Cand4
Log "=== LOADTEST CHAIN COMPLETE ok=$ok ==="
