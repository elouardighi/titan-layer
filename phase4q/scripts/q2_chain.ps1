# Phase 4Q watcher chain (TITAN Q2 research prep). Non-elevated main script.
# Sequence: wait for IQ3 bench + CAND4-restore chain to finish -> UAC-format D: NTFS
# (elevated helper) -> move spare qwen3.5 GGUF C:->D: -> download ISTA IQ2_S shard1 to D:
# -> copy PLE shard alongside -> stop CAND4 -> short ISTA load test (port 1236)
# -> reload CAND4. Every failure path reloads CAND4 and logs to phase4q\Q2-CHAIN-LOG.md.
# Follow-up (manual/agent turn): phase0_ad.py A/Bs + bench_ista.py @102K nc5/9/13/17.
$ErrorActionPreference = "Continue"
$ROOT = "C:\Users\SAKISAKI\TITAN AI MODUL"
$LOG = "$ROOT\phase4q\Q2-CHAIN-LOG.md"
$PY = "C:\Users\SAKISAKI\AppData\Local\Programs\Python\Python312\python.exe"
$HF = "C:\Users\SAKISAKI\AppData\Local\Programs\Python\Python312\Scripts\hf.exe"
$SERVER = "$ROOT\vendor\llama.cpp\b13016\llama-server.exe"
function Log($m) { $line = "[$(Get-Date -Format 'HH:mm:ss')] $m"; $line | Tee-Object -FilePath $LOG -Append }
function Restore-Cand4 {
    Log "Reloading CAND4 (production)..."
    $rs = "$env:LOCALAPPDATA\Temp\opencode\restore_cand4d.py"
    if (Test-Path $rs) { & $PY $rs *>> $LOG }
    else {
        Log "restore_cand4d.py missing - trying gateway load"
        try { Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:1234/api/engine/load" -TimeoutSec 120 | Out-Null } catch { Log "gateway load err: $($_.Exception.Message)" }
    }
    Log "CAND4 reload attempted"
}

Log "=== Q2 chain watcher started (pid $PID) ==="
Log "Waiting for IQ3 bench (bench_iq3.py) + its CAND4 restore to finish. Nothing will be touched before then."
$deadline = (Get-Date).AddHours(4)
$pollI = 0
while ((Get-Date) -lt $deadline) {
    $busy = Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like "*bench_iq3.py*" -or $_.CommandLine -like "*restore_cand4*" }
    if (-not $busy) { break }
    $pollI++
    if ($pollI % 10 -eq 1) { Log "still waiting: $(($busy | ForEach-Object { $_.ProcessId }) -join ',')" }
    Start-Sleep 20
}
if ($busy) { Log "TIMEOUT after 4h waiting for IQ3 chain - exiting without touching anything"; exit 0 }
Start-Sleep 5
Log "IQ3 chain done."
try {
    $rows = (Get-Content "$ROOT\phase3k\results\bench_iq3.jsonl" | Measure-Object -Line).Lines
    Log "IQ3 bench rows total: $rows"
    Get-Content "$ROOT\phase3k\LOG.md" -Tail 15 | ForEach-Object { Log "IQ3LOG: $_" }
} catch { Log "IQ3 log read err: $($_.Exception.Message)" }

# --- Format D: NTFS via elevated helper (skipped if user already formatted NTFS) ---
$marker = "$ROOT\phase4q\d-format-done.txt"
if (Test-Path $marker) { Remove-Item $marker }
$dv0 = Get-Volume -DriveLetter D -ErrorAction SilentlyContinue
if ($dv0 -and $dv0.FileSystem -eq "NTFS" -and $dv0.SizeRemaining -gt 40GB) {
    Log "D: already NTFS ($([math]::Round($dv0.SizeRemaining/1GB,1))GB free, user-formatted) - skipping UAC format step"
    "done manual NTFS $(Get-Date -Format o)" | Out-File -FilePath $marker -Encoding utf8
} else {
    $helper = "$ROOT\phase4q\scripts\format_d_ntfs.ps1"
    Log "Launching elevated format helper - WATCH FOR UAC PROMPT AND CLICK YES"
    try {
        $p = Start-Process powershell -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$helper`"" -PassThru -Wait
        Log "elevated format helper exit=$($p.ExitCode)"
    } catch { Log "ELEVATION FAILED: $($_.Exception.Message)" }
    Start-Sleep 3
}
if (-not (Test-Path $marker)) {
    Log "D: NTFS not confirmed - ABORTING Q2 prep (no download to FAT32)"
    Restore-Cand4
    Log "CHAIN ABORTED at format step"
    exit 1
}
$dv = Get-Volume -DriveLetter D
Log "D: NTFS ready. freeGB=$([math]::Round($dv.SizeRemaining/1GB,1))"
New-Item -ItemType Directory -Force D:\models | Out-Null

# --- Move spare qwen3.5 GGUF C:->D: (frees C:, source deleted only after size verify) ---
$src = "$ROOT\models\titan\qwen3.5-35b-a3b-q4_k_m.gguf"
if (Test-Path $src) {
    try {
        $sz = (Get-Item $src).Length
        Copy-Item $src "D:\models\qwen3.5-35b-a3b-q4_k_m.gguf" -Force
        $dsz = (Get-Item "D:\models\qwen3.5-35b-a3b-q4_k_m.gguf").Length
        if ($dsz -eq $sz) {
            Remove-Item $src
            Log "moved qwen3.5 ($([math]::Round($sz/1GB,2))GB) C:->D: (reversible: D:\models\); C: free now $([math]::Round((Get-PSDrive C).Free/1GB,1))GB"
        } else { Log "qwen3.5 copy size mismatch ($dsz vs $sz) - source KEPT on C:" }
    } catch { Log "qwen3.5 move err: $($_.Exception.Message) - source kept" }
} else { Log "qwen3.5 not on C: (already moved?)" }

# --- Download ISTA IQ2_S shard 1 to D: ---
$ista = "Qwen4-35B-A3B-GSQ-RCO-IQ2_S-00001-of-00002.gguf"
if (-not (Test-Path "D:\models\$ista")) {
    Log "Downloading ISTA IQ2_S shard1 (13.4GB) via hf to D:\models ..."
    & $HF download ISTA-DASLab/Qwen4-35B-A3B-GSQ-RCO-GGUF $ista --local-dir D:\models *>> $LOG
}
$if = Get-Item "D:\models\$ista" -ErrorAction SilentlyContinue
if (-not $if -or $if.Length -lt 12000000000) {
    Log "ISTA download FAILED/incomplete (exists=$(($null -ne $if)) bytes=$(if($if){$if.Length}else{0})) - aborting"
    Restore-Cand4
    Log "CHAIN ABORTED at download step"
    exit 2
}
Log "ISTA shard1 OK bytes=$($if.Length) ($([math]::Round($if.Length/1GB,2))GB)"

# --- PLE shard2 copy alongside ISTA (byte-identical UD shard2, documented reuse) ---
$pleSrc = "$ROOT\models\titan\Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf"
$pleDst = "D:\models\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-00002-of-00002.gguf"
if (-not (Test-Path $pleDst)) {
    Log "Copying PLE shard2 (11.5GB) alongside ISTA..."
    Copy-Item $pleSrc $pleDst
}
if ((Get-Item $pleDst).Length -ne (Get-Item $pleSrc).Length) {
    Log "PLE copy size mismatch - aborting"
    Restore-Cand4
    Log "CHAIN ABORTED at PLE copy step"
    exit 3
}
Log "PLE shard alongside ISTA OK"

# --- Stop CAND4 for the load test (VRAM is single-tenant) ---
try { Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:1234/api/engine/stop" -TimeoutSec 30 | Out-Null; Log "gateway engine stop sent" } catch { Log "gateway stop err: $($_.Exception.Message)" }
Start-Sleep 4
$still = Get-Process llama-server -ErrorAction SilentlyContinue
if ($still) { $still | Stop-Process -Force; Log "killed remaining llama-server pid(s): $(($still | ForEach-Object { $_.Id }) -join ',')" }
Start-Sleep 3

# --- Short load test: ISTA on port 1236, ctx4096 (IQ1-tensor kernel check on b13016) ---
$outF = "$ROOT\phase4q\results\ista-loadtest-out.txt"
$errF = "$ROOT\phase4q\results\ista-loadtest-err.txt"
Log "Short load test: ISTA IQ2_S ctx4096 port 1236..."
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
        $body = @{ prompt = "Hello, my name is"; n_predict = 16; temperature = 0.0 } | ConvertTo-Json
        $r = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:1236/completions" -Body $body -ContentType "application/json" -TimeoutSec 300
        Log "LOADTEST PASS - generation: $($r.content)"
    } catch { Log "LOADTEST completion err: $($_.Exception.Message)" }
} else {
    Log "LOADTEST FAIL - server did not become healthy (exit=$($srv.HasExited))"
}
if (-not $srv.HasExited) { Stop-Process -Id $srv.Id -Force -ErrorAction SilentlyContinue }
Start-Sleep 3
if (Test-Path $errF) { Log "--- ista server stderr tail ---"; Get-Content $errF -Tail 25 | ForEach-Object { Log "SRV: $_" } }

# --- Restore production CAND4 ---
Restore-Cand4
Log "=== Q2 PREP DONE. Next steps (follow-up turn): Phase0 MMVQ/d1 A/B (phase4q\scripts\phase0_ad.py, run twice: base + PHASE0_TAG=nommvq with GGML_VK_DISABLE_MMVQ=1), then ISTA bench ISTA-NC5/9/13/17-1024 (phase4q\scripts\bench_ista.py), needle-gated, then Tier-A expert-IQ3_S requantize decision. ==="
Log "CHAIN COMPLETE ok=$ok"
