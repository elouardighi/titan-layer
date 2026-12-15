<#
.SYNOPSIS
  ONE-COMMAND first-run bundle for the PLE harness: preflight, then
  kit validate -> kit check -> one dev task (wind-diaphragm-shear),
  stopping at the first failure. See UNBLOCK_CHECKLIST.md (steps a-g)
  and FIRST_DEV_TASK.md for the full manual runbook this wraps.

.DESCRIPTION
  Preflight (Windows side, clear [PASS]/[FAIL]/[WARN] per requirement):
    VT-x/SVM firmware, wsl.exe, Docker, harness static files,
    submission.yaml settings parse (+ any *.json in the entry),
    LF line endings, HF token presence, Vertex-proxy config,
    Linux path resolution, python/uv/gcloud presence (info).
  Real run then delegates validate+check to run_kit_check.ps1 (same
  directory) as a child process, then runs ONE dev task via WSL bash:
    uv run python eval/run.py <entry> --env-file local.env --tasks wind-diaphragm-shear --trials 1
  and finally `kit artifacts` review. Each stage stops the sequence
  on its first non-zero exit, with remediation text drawn from
  UNBLOCK_CHECKLIST.md.

  -DryRun: prints the full plan and runs ONLY static Windows-side
  checks (file existence, submission.yaml text parse, *.json parse,
  path resolution, env-presence without echoing values). It invokes
  NO wsl, NO docker, NO kit, NO eval. Exit 0 means the static checks
  themselves ran cleanly (requirement FAILs such as "no Docker yet"
  are reported, not hidden); exit 1 means a static/harness defect.
  WSL-side existence (~/ple, ~/titan-ple, ~/ple/local.env, in-WSL
  docker/uv/gcloud) is NOT checked in DryRun by design; the real
  stages fail honestly there if it is missing.

  HF token gates ONLY the eval stage; Vertex-proxy config gates
  check+eval; neither gates `kit validate` (UNBLOCK_CHECKLIST (e)/(f)).
  -PlaceholderProxy substitutes http://localhost:4000 + a dummy key:
  that passes the stage-2 settings gate and proves stages 1-4, but
  fails honestly at the stage-5 model probe (checklist (f)).

.EXAMPLE
  .\FIRST_RUN.ps1 -DryRun
  .\FIRST_RUN.ps1 -DryRun -ValidateOnly

.EXAMPLE
  $env:MODEL_PROXY_URL = 'http://localhost:4000'   # real kit/model_proxy
  $env:MODEL_PROXY_KEY = '<key given to kit/model_proxy/start.sh>'
  $env:HF_TOKEN = '<hf read token>'                # or ~/ple/local.env in WSL
  .\FIRST_RUN.ps1
#>
[CmdletBinding()]
param(
  [string]$Distro = 'Ubuntu',
  [string]$PleRepoLinux = '',
  [string]$EntryLinux = '',
  [string]$EnvFileLinux = 'local.env',
  [string]$EnvFileWindows = '',
  [string]$Task = 'wind-diaphragm-shear',
  [switch]$DryRun,
  [switch]$ValidateOnly,
  [switch]$SkipCheck,
  [switch]$SkipEval,
  [switch]$SkipArtifacts,
  [switch]$PlaceholderProxy,
  [switch]$Force
)

$ErrorActionPreference = 'Continue'
$script:HarnessDir = $PSScriptRoot
if (-not $script:HarnessDir) { $script:HarnessDir = (Get-Location).Path }

$script:Results = @()
$script:StaticDefect = $false

function Add-Result {
  param([string]$Status, [string]$Requirement, [string]$Evidence, [string]$Remediation = '')
  $script:Results += [pscustomobject]@{ Status = $Status; Requirement = $Requirement; Evidence = $Evidence; Remediation = $Remediation }
  $color = switch ($Status) { 'PASS' { 'Green' } 'FAIL' { 'Red' } 'WARN' { 'Yellow' } default { 'Cyan' } }
  Write-Host ("[{0}] {1} - {2}" -f $Status, $Requirement, $Evidence) -ForegroundColor $color
  if ($Remediation -and $Status -ne 'PASS') { Write-Host "       fix: $Remediation" }
}

# --- helpers copied/adapted from run_kit_check.ps1 (lines 44-79) ----------
function Resolve-LinuxPath {
  param([string]$Value, [string]$EnvValue, [string]$Fallback)
  if ($Value) { return $Value }
  if ($EnvValue) { return $EnvValue }
  return $Fallback
}

function Normalize-HomePath {
  param([string]$PathValue)
  if ($PathValue.StartsWith('~/')) { return '$HOME/' + $PathValue.Substring(2) }
  return $PathValue
}

function Assert-SafeEnvValue {
  param([string]$Name, [string]$Value)
  $bad = [char[]]@([char]'"', [char]"'", [char]'$', [char]'`', [char]'\', [char]';', [char]'|', [char]'&', [char]'<', [char]'>', [char]10, [char]13)
  if ($Value.IndexOfAny($bad) -ge 0) {
    throw "$Name contains a character that cannot be passed safely to bash (quote, dollar, backslash, semicolon, pipe, ampersand, angle bracket, or newline). Set a plain single-line value."
  }
}

function Assert-SafeLinuxPath {
  param([string]$Name, [string]$PathValue)
  $rest = $PathValue
  if ($PathValue.StartsWith('$HOME/')) {
    $rest = $PathValue.Substring(6)
  } elseif (-not $PathValue.StartsWith('/')) {
    throw "$Name must be an absolute Linux path or start with `$HOME/ or ~/ (got: $PathValue). Example: -PleRepoLinux '$HOME/ple'."
  }
  $bad = [char[]]@([char]'"', [char]"'", [char]'`', [char]'\', [char]';', [char]'|', [char]'&', [char]'<', [char]'>', [char]10, [char]13)
  if ($rest.IndexOfAny($bad) -ge 0 -or $rest.Contains('$')) {
    throw "$Name contains a character that cannot be passed safely to bash (quote, dollar, backslash, semicolon, pipe, ampersand, angle bracket, or newline)."
  }
}

function Get-EnvFileKeys {
  # Returns hashtable key -> non-empty bool for a KEYlocal.env-style file.
  # Values are never returned or printed.
  param([string]$Path)
  $map = @{}
  if (-not $Path -or -not (Test-Path $Path)) { return $map }
  foreach ($line in (Get-Content $Path -ErrorAction SilentlyContinue)) {
    if ($line -match '^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(\S.*)?$') {
      $v = $Matches[2]
      $map[$Matches[1]] = [bool]($v -and $v.Trim().Trim('"').Trim("'"))
    }
  }
  return $map
}

function Test-PlaceholderValue {
  param([string]$Value)
  return ($Value -eq 'TODO_SET_ME' -or $Value -match '^(dummy|TODO|CHANGE_ME|your[_-])' -or $Value -match '^<.*>$')
}

# --- resolve Linux paths (same defaults as run_kit_check.ps1:99-103) -------
$pleRepo = Normalize-HomePath (Resolve-LinuxPath $PleRepoLinux $env:PLE_REPO_LINUX '$HOME/ple')
$entry = Normalize-HomePath (Resolve-LinuxPath $EntryLinux $env:PLE_ENTRY_LINUX '$HOME/titan-ple')

$doCheck = -not ($ValidateOnly -or $SkipCheck)
$doEval = $doCheck -and -not $SkipEval
$childPwsh = $null
foreach ($c in 'powershell', 'pwsh') {
  $cmd = Get-Command $c -ErrorAction SilentlyContinue
  if ($cmd) { $childPwsh = $cmd.Source; break }
}

Write-Host '=== FIRST_RUN preflight (Windows side; WSL-side state is proven by the real stages) ==='
if ($DryRun) { Write-Host '[DRYRUN] static checks only - no wsl/docker/kit/eval will be invoked.' -ForegroundColor Cyan }

# --- 1. VT-x / SVM firmware -------------------------------------------------
# Signals: Get-ComputerInfo HyperVRequirements (run_kit_check.ps1:120-134)
# plus CIM fallback, because HyperVRequirements returns a blank string on
# some hosts (observed 2026-12-15) while systeminfo/CIM report the truth.
$vtYes = $false; $vtNo = $false; $vtEvidence = @()
try {
  $info = Get-ComputerInfo -Property HyperVRequirements -ErrorAction Stop
  $reqLines = @($info.HyperVRequirements | Where-Object { $_ -and $_.Trim() })
  if ($reqLines.Count) { $vtEvidence += ($reqLines -join ' | ') } else { $vtEvidence += 'Get-ComputerInfo HyperVRequirements: <blank on this host>' }
  $reqText = ($reqLines -join "`n")
  if ($reqText -match 'Virtualization Enabled In Firmware:\s*Yes') { $vtYes = $true }
  if ($reqText -match 'Virtualization Enabled In Firmware:\s*No\b') { $vtNo = $true }
} catch { $vtEvidence += "Get-ComputerInfo failed: $($_.Exception.Message)" }
try {
  $cpu = Get-CimInstance Win32_Processor -ErrorAction Stop | Select-Object -First 1
  if ($null -ne $cpu.VirtualizationFirmwareEnabled) {
    $vtEvidence += "CIM VirtualizationFirmwareEnabled=$($cpu.VirtualizationFirmwareEnabled), SLAT=$($cpu.SecondLevelAddressTranslationExtensions)"
    if ($cpu.VirtualizationFirmwareEnabled) { $vtYes = $true } else { $vtNo = $true }
  }
} catch { $vtEvidence += "CIM Win32_Processor failed: $($_.Exception.Message)" }
$vtEvidenceText = $vtEvidence -join '; '
if ($vtYes -and -not $vtNo) {
  Add-Result 'PASS' 'VT-x/SVM firmware virtualization' $vtEvidenceText
} elseif ($vtNo -and -not $vtYes) {
  Add-Result 'FAIL' 'VT-x/SVM firmware virtualization' $vtEvidenceText 'UNBLOCK_CHECKLIST.md (a) lines 28-58: enter BIOS/UEFI (Dell F2 Security, HP Esc/F10 Advanced-VTx, Lenovo F1/F2, ASUS/MSI Del Advanced-CPU SVM, Acer F2 Main, Gigabyte Del), enable Intel Virtualization Technology / SVM Mode, Save & Exit (F10), then verify Task Manager > Performance > CPU > Virtualization: Enabled (cross-check: systeminfo). Do not install Docker/WSL until then.'
} elseif ($vtYes -and $vtNo) {
  Add-Result 'WARN' 'VT-x/SVM firmware virtualization (conflicting signals)' $vtEvidenceText 'Signals conflict; trust Task Manager > Performance > CPU > Virtualization and `systeminfo` (Virtualization Enabled In Firmware). Checklist (a) lines 46-58.'
} else {
  Add-Result 'WARN' 'VT-x/SVM firmware virtualization (indeterminate)' $vtEvidenceText 'Could not confirm from Windows APIs; verify Task Manager > Performance > CPU > Virtualization: Enabled, or run `systeminfo`. Checklist (a) lines 46-58. Real WSL stages will fail honestly if it is still off.'
}
$vtFailed = ($script:Results[-1].Status -eq 'FAIL')

# --- 2. wsl.exe presence (presence only; not started in DryRun) -------------
if (Get-Command wsl -ErrorAction SilentlyContinue) {
  Add-Result 'PASS' 'WSL2 (wsl.exe present)' "wsl.exe found$($(if ($DryRun) { '; DryRun does not start it' }))" 
} else {
  Add-Result 'FAIL' 'WSL2 (wsl.exe present)' 'wsl.exe not found on PATH' 'UNBLOCK_CHECKLIST.md (b) lines 66-96: `wsl --status; wsl --list --verbose`; if no distro, from Administrator PowerShell `wsl --install` (or `wsl --install -d Ubuntu-24.04`), reboot [USER-ONLY], create distro user [USER-ONLY], then `wsl --set-default-version 2`.'
}
$wslFailed = ($script:Results[-1].Status -eq 'FAIL')

# --- 3. Docker (Windows-side presence; WSL-side daemon is authoritative) ---
$dockerCmd = Get-Command docker -ErrorAction SilentlyContinue
$dockerExe = Test-Path 'C:\Program Files\Docker\Docker\Docker Desktop.exe'
if ($dockerCmd -or $dockerExe) {
  Add-Result 'PASS' 'Docker (Windows-side presence)' "docker CLI=$([bool]$dockerCmd), Docker Desktop.exe=$dockerExe; WSL-side daemon/socket rechecked by kit check stage 4"
} else {
  Add-Result 'FAIL' 'Docker (Windows-side presence)' 'no docker CLI on PATH and no Docker Desktop.exe under Program Files (DryRun/Windows-side check)' 'UNBLOCK_CHECKLIST.md (c) lines 119-152: install Docker Desktop for Windows [USER-ONLY admin/reboot], keep "Use the WSL 2 based engine", Settings > Resources > WSL Integration on for your distro, >=6 CPUs / 16.25 GB RAM, then verify `docker version` and `docker run --rm hello-world` in PowerShell AND inside WSL. kit check needs a LOCAL daemon (remote DOCKER_HOST unsupported).'
}
$dockerFailed = ($script:Results[-1].Status -eq 'FAIL')

# --- 4. Harness static files (Windows side, $PSScriptRoot) ------------------
$requiredFiles = @('submission.yaml', 'serve.py', 'harness.py', 'model_client.py', 'taskbridge.py', 'local_session.py', 'offline_test.py', 'requirements.txt', 'run_kit_check.ps1', 'UNBLOCK_CHECKLIST.md', 'FIRST_DEV_TASK.md')
$missingFiles = @($requiredFiles | Where-Object { -not (Test-Path (Join-Path $script:HarnessDir $_)) })
if ($missingFiles.Count -eq 0) {
  Add-Result 'PASS' 'harness static files' "$($requiredFiles.Count) required files present in $script:HarnessDir"
} else {
  Add-Result 'FAIL' 'harness static files' "missing: $($missingFiles -join ', ')" 'Restore/copy the complete ple_harness entry (TitanHarness + run_kit_check.ps1 + UNBLOCK_CHECKLIST.md + FIRST_DEV_TASK.md) and re-run. Entry must hold submission.yaml, serve.py, harness.py, model_client.py, taskbridge.py, requirements.txt.'
  $script:StaticDefect = $true
}

# --- 5. submission.yaml settings parse + *.json parse -----------------------
$subPath = Join-Path $script:HarnessDir 'submission.yaml'
$subText = ''
if (Test-Path $subPath) { $subText = Get-Content $subPath -Raw }
$subProblems = @()
if ($subText -notmatch '(?m)^name:\s*\S+') { $subProblems += 'no name:' }
if ($subText -notmatch '(?m)^model_api:\s*google-cloud/\S+') { $subProblems += 'model_api is not google-cloud/<id>' }
if ($subText -notmatch '(?m)^install:') { $subProblems += 'no install:' }
if ($subText -notmatch '(?m)^serve:.*serve\.py') { $subProblems += 'serve: does not reference serve.py' }
if ($subText -match 'requirements\.txt' -and -not (Test-Path (Join-Path $script:HarnessDir 'requirements.txt'))) { $subProblems += 'install references missing requirements.txt' }
$modelLine = ([regex]::Match($subText, '(?m)^model_api:\s*(\S+)')).Groups[1].Value
if ($subProblems.Count -eq 0) {
  Add-Result 'PASS' 'submission.yaml settings' "name/model_api/install/serve present; model_api=$modelLine (checklist (g) stage 1: `uv run python -m kit validate <entry>` -> exit 0, `ok: titan-ple, google-cloud/gemini-3.8-flash ...; egress <hosts>`)"
} else {
  Add-Result 'FAIL' 'submission.yaml settings' "problems: $($subProblems -join '; ')" 'Fix submission.yaml per README.md "What an entry is" (plain scalars must not be secrets); see UNBLOCK_CHECKLIST.md (g) lines 316-319 for the expected validate output.'
  $script:StaticDefect = $true
}
$jsonFiles = @(Get-ChildItem $script:HarnessDir -Filter '*.json' -File -ErrorAction SilentlyContinue)
if ($jsonFiles.Count -eq 0) {
  Add-Result 'INFO' 'entry *.json settings' 'none in entry (submission.yaml is the settings file; check.json is a kit OUTPUT under ~/.cache/plebench/<name>/ in WSL - checklist (g) line 340)'
} else {
  $jsonBad = @()
  foreach ($jf in $jsonFiles) { try { $null = Get-Content $jf.FullName -Raw | ConvertFrom-Json -ErrorAction Stop } catch { $jsonBad += $jf.Name } }
  if ($jsonBad.Count -eq 0) { Add-Result 'PASS' 'entry *.json settings' "$($jsonFiles.Count) json file(s) parse: $($jsonFiles.Name -join ', ')" }
  else { Add-Result 'FAIL' 'entry *.json settings' "unparseable: $($jsonBad -join ', ')" 'Fix the JSON above; it must parse before any kit stage can trust the entry.'; $script:StaticDefect = $true }
}

# --- 6. LF line endings (kit files stage; Windows copies must stay LF) -----
$crlfFiles = @()
foreach ($f in (Get-ChildItem $script:HarnessDir -File -ErrorAction SilentlyContinue)) {
  if ($f.Extension -in '.py', '.ps1', '.md', '.yaml', '.txt', '.gitignore' -or $f.Name -eq '.gitignore') {
    $t = [IO.File]::ReadAllText($f.FullName)
    if ($t.Contains("`r`n")) { $crlfFiles += $f.Name }
  }
}
if ($crlfFiles.Count -eq 0) {
  Add-Result 'PASS' 'LF line endings' 'all text files LF-only (kit files stage refuses CRLF/symlink-broken copies)'
} else {
  Add-Result 'WARN' 'LF line endings' "CRLF found in: $($crlfFiles -join ', ')" 'UNBLOCK_CHECKLIST.md (d) lines 175-182 + (b) lines 105-109: copy the entry INSIDE the Linux filesystem under ~ (never /mnt/c), `git config core.autocrlf input`, .gitattributes `* text=auto eol=lf`, commit as its own repo.'
}

# --- 7. HF token presence (eval stage only; values never printed) ----------
$hfFromEnv = [bool]$env:HF_TOKEN
$envFileKeys = @{}
$envFileUsed = ''
$candidates = @()
if ($EnvFileWindows) { $candidates += $EnvFileWindows }
if ($env:PLE_ENV_FILE) { $candidates += $env:PLE_ENV_FILE }
$candidates += (Join-Path $script:HarnessDir 'local.env')
foreach ($cand in $candidates) {
  if ($cand -and (Test-Path $cand)) { $envFileKeys = Get-EnvFileKeys $cand; $envFileUsed = $cand; break }
}
$hfFromFile = [bool]$envFileKeys['HF_TOKEN']
$hfPlaceholder = $env:HF_TOKEN -and (Test-PlaceholderValue $env:HF_TOKEN)
if ($hfPlaceholder) { $hfFromFile = $false; $hfFromEnv = $false }
$hfStatus = if (($hfFromEnv -or $hfFromFile) -and -not $hfPlaceholder) { 'PASS' } else { 'FAIL' }
$hfEvidence = "env HF_TOKEN set=$hfFromEnv, env-file HF_TOKEN=$hfFromFile$(if ($envFileUsed) { " (file $envFileUsed, keys only)" } else { ', no Windows-side env file found' }); WSL authoritative file is ~/ple/local.env (not read in DryRun)"
$hfRemediation = 'UNBLOCK_CHECKLIST.md (e) lines 205-225 [USER-ONLY]: sign in to Hugging Face, accept gated terms at huggingface.co/datasets/google/physical-engineerings-last-exam, create a read token at huggingface.co/settings/tokens, store it as HF_TOKEN in ~/ple/local.env OUTSIDE the entry (never commit), or `uv run hf auth login` in ~/ple. Needed only at eval time - kit validate/check do not need it.'
if ($hfPlaceholder) { $hfEvidence += '; value looks like a placeholder' }
if ($hfStatus -eq 'FAIL' -and -not $doEval) {
  Add-Result 'WARN' 'HF token (eval-only; eval skipped)' $hfEvidence $hfRemediation
} else {
  Add-Result $hfStatus 'HF token' $hfEvidence $hfRemediation
}
$hfFailed = ($script:Results[-1].Status -eq 'FAIL')

# --- 8. Vertex-proxy config (check+eval; presence/shape only, no probe) ----
$proxyUrl = $env:MODEL_PROXY_URL
$proxyKey = $env:MODEL_PROXY_KEY
$vertexProj = $env:VERTEXAI_PROJECT
if (-not $proxyUrl -and $envFileKeys['MODEL_PROXY_URL']) { $proxyUrl = '<set in env file>' }
if (-not $vertexProj -and $envFileKeys['VERTEXAI_PROJECT']) { $vertexProj = '<set in env file>' }
$gcloud = [bool](Get-Command gcloud -ErrorAction SilentlyContinue)
$proxyRemediation = 'UNBLOCK_CHECKLIST.md (f) lines 244-266 [USER-ONLY]: create/select a GCP project with billing + Vertex AI API, `gcloud auth application-default login`, `export VERTEXAI_PROJECT=<project>`, `export MODEL_PROXY_KEY=$(openssl rand -hex 24)`, start `cd ~/ple && kit/model_proxy/start.sh &`, `export MODEL_PROXY_URL=http://localhost:4000`, verify `curl -s http://localhost:4000/v1/models -H "Authorization: Bearer $MODEL_PROXY_KEY"`. Keep MODEL_PROXY_URL/KEY + HF_TOKEN in ~/ple/local.env outside the entry.'
if ($PlaceholderProxy) {
  Add-Result 'WARN' 'Vertex proxy (PLACEHOLDER dry-run)' 'using http://localhost:4000 + dummy-dry-run-key: passes kit stage-2 settings gate (checklist (f) lines 272-283), FAILS honestly at stage-5 model probe (lines 284-299); proves stages 1-4 only, never "ready to submit"' $proxyRemediation
} elseif (-not $proxyUrl -or -not $proxyKey) {
  if (-not $doCheck) {
    Add-Result 'WARN' 'Vertex proxy config (check/eval only; skipped)' "MODEL_PROXY_URL set=$([bool]$proxyUrl), MODEL_PROXY_KEY set=$([bool]$proxyKey), VERTEXAI_PROJECT set=$([bool]$vertexProj), gcloud(Windows PATH)=$gcloud; not needed for kit validate" $proxyRemediation
  } else {
    Add-Result 'FAIL' 'Vertex proxy config' "MODEL_PROXY_URL set=$([bool]$proxyUrl), MODEL_PROXY_KEY set=$([bool]$proxyKey), VERTEXAI_PROJECT set=$([bool]$vertexProj), gcloud(Windows PATH)=$gcloud" $proxyRemediation
  }
} elseif ((Test-PlaceholderValue $proxyUrl) -or (Test-PlaceholderValue $proxyKey) -or $proxyUrl -eq 'TODO_SET_ME' -or $proxyKey -eq 'TODO_SET_ME') {
  Add-Result 'FAIL' 'Vertex proxy config (placeholder)' 'MODEL_PROXY_URL/KEY present but placeholder-shaped (TODO_SET_ME fails the stage-2 url_problem gate; checklist (f) lines 275-283)' $proxyRemediation
} elseif ($proxyUrl -notmatch '^https?://[^/@\s:]+(:\d+)?/?$') {
  Add-Result 'FAIL' 'Vertex proxy config (URL shape)' "MODEL_PROXY_URL does not look like http(s)://host[:port] with no credentials/query/fragment: $proxyUrl" 'Set e.g. MODEL_PROXY_URL=http://localhost:4000 (checklist (f) lines 252-256); kit url_problem() requires http(s) URL with host, valid port, no user/password/query/fragment.'
} else {
  $gNote = if ($gcloud) { 'gcloud on Windows PATH' } else { 'gcloud not on Windows PATH (WSL-side gcloud is authoritative; install per Google docs if absent there)' }
  Add-Result 'PASS' 'Vertex proxy config' "URL+KEY present, URL shape ok ($proxyUrl), VERTEXAI_PROJECT set=$([bool]$vertexProj), $gNote; reachability NOT probed here - kit check stage-5 model probe is the authority (checklist (f) lines 284-292)"
}
$proxyFailed = ($script:Results[-1].Status -eq 'FAIL')

# --- 9. Linux path resolution ----------------------------------------------
try {
  Assert-SafeLinuxPath 'PleRepoLinux' $pleRepo
  Assert-SafeLinuxPath 'EntryLinux' $entry
  if ($Task -notmatch '^[a-z0-9][a-z0-9-]*$') { throw "Task id unsafe: $Task" }
  if ($EnvFileLinux -notmatch '^[A-Za-z0-9._/-]+$' -or $EnvFileLinux.Contains('..')) { throw "EnvFileLinux unsafe: $EnvFileLinux" }
  Add-Result 'PASS' 'Linux path resolution' "Distro=$Distro ple=$pleRepo entry=$entry envFile=$EnvFileLinux task=$Task; WSL-side existence NOT checked in DryRun (real stages fail honestly); layout per checklist (d) lines 171-182: clone ple to ~/ple, entry copy to ~/titan-ple as its OWN committed git repo on Linux fs, never /mnt/c"
} catch {
  Add-Result 'FAIL' 'Linux path resolution' $_.Exception.Message 'Use -PleRepoLinux ''$HOME/ple'' / -EntryLinux ''$HOME/titan-ple'' (or $env:PLE_REPO_LINUX / $env:PLE_ENTRY_LINUX) with plain characters only.'
  $script:StaticDefect = $true
}

# --- 10. python / uv (Windows info; WSL authoritative) ----------------------
$pyCmd = Get-Command python -ErrorAction SilentlyContinue
$uvCmd = Get-Command uv -ErrorAction SilentlyContinue
Add-Result 'INFO' 'python/uv (Windows PATH, info only)' "python=$([bool]$pyCmd), uv=$([bool]$uvCmd); WSL-side uv is authoritative - checklist (d) lines 165-186 (`uv run python -m kit models` -> 11 google-cloud models)"

# --- summary + gates ---------------------------------------------------------
$nPass = @($script:Results | Where-Object Status -eq 'PASS').Count
$nFail = @($script:Results | Where-Object Status -eq 'FAIL').Count
$nWarn = @($script:Results | Where-Object Status -eq 'WARN').Count
Write-Host ''
Write-Host "preflight summary: PASS=$nPass FAIL=$nFail WARN=$nWarn (requested: validate=$true check=$doCheck eval=$doEval)"

$gates = @()
if ($vtFailed) { $gates += 'VT-x/SVM firmware FAIL gates all real stages' }
if ($wslFailed) { $gates += 'wsl.exe FAIL gates all real stages' }
if ($dockerFailed -and $doCheck) { $gates += 'Docker FAIL gates kit check + eval (validate alone does not need Docker)' }
if ($hfFailed -and $doEval) { $gates += 'HF token FAIL gates the eval stage only' }
if ($proxyFailed -and $doCheck) { $gates += 'Vertex proxy FAIL gates kit check + eval (validate alone needs no proxy)' }
if ($script:StaticDefect) { $gates += 'static harness defect gates everything' }

# --- plan (printed in both modes; exact commands, secrets redacted) --------
Write-Host ''
Write-Host '=== plan (stop-on-first-failure) ==='
Write-Host " 0. preflight above"
Write-Host " 1. validate : (delegates) run_kit_check.ps1 -ValidateOnly -Distro $Distro -PleRepoLinux `"$pleRepo`" -EntryLinux `"$entry`""
Write-Host "    expect: exit 0, 'ok: titan-ple, google-cloud/gemini-3.8-flash (Gemini 3.8 Flash); egress <hosts>'  [UNBLOCK (g)1]"
if ($doCheck) {
  Write-Host " 2. check    : (delegates) run_kit_check.ps1 -Distro $Distro  (same paths; env MODEL_PROXY_URL/KEY exported by runner)"
  Write-Host "    expect: [PASS] submission.yaml -> model(settings) -> files -> build -> model(probe) -> listen -> smoke; [WARN] mcp + [WARN] artifacts expected today; final 'ready to submit' only with real proxy + committed artifacts, else 'not ready: fix the FAIL lines above'; exit 0/1/130  [UNBLOCK (g)2]"
} else { Write-Host ' 2. check    : SKIPPED by -ValidateOnly/-SkipCheck' }
if ($doEval) {
  Write-Host " 3. eval-one : wsl -d $Distro -e bash -lc `"cd `"$pleRepo`" && uv run python eval/run.py `"$entry`" --env-file $EnvFileLinux --tasks $Task --trials 1`""
  Write-Host "    expect: Harbor 0.20.0 preflight -> gated download (first time) -> build reuse -> trial -> verifier; normalized 0..1 score table + results.json under runs/titan-ple-<time>/; export to <entry>/artifacts/$Task/; exit 0 ok / 1 unmeasured-or-bad-artifacts / 130 Ctrl-C  [FIRST_DEV_TASK 2-3]"
  if (-not $SkipArtifacts) { Write-Host " 4. artifacts: wsl -d $Distro -e bash -lc `"cd `"$pleRepo`" && uv run python -m kit artifacts `"$entry`"`"  (expect exit 0 = accepted, warnings ok; then commit harness+artifacts together)  [UNBLOCK (g)4]" }
} else { Write-Host ' 3. eval-one : SKIPPED by -ValidateOnly/-SkipCheck/-SkipEval' }

if ($DryRun) {
  if ($script:StaticDefect) {
    Write-Host ''
    Write-Host '[FAIL] DRYRUN static checks found a harness defect (see FAIL lines above). No wsl/docker/kit/eval was invoked.' -ForegroundColor Red
    exit 1
  }
  Write-Host ''
  Write-Host "DRYRUN RESULT: PLAN_OK_WITH_BLOCKERS pass=$nPass fail=$nFail warn=$nWarn - static checks clean, plan printed above; real run is gated by the FAIL lines shown (fix per remediation, then re-run without -DryRun). No wsl/docker/kit/eval was invoked." -ForegroundColor Cyan
  if ($gates.Count) { Write-Host "gates affecting a real run: $($gates -join '; ')" }
  exit 0
}

if ($gates.Count -and -not $Force) {
  Write-Host ''
  Write-Host "[FAIL] preflight gates block the real run: $($gates -join '; '). Fix per remediation above (UNBLOCK_CHECKLIST.md), or re-run with -Force to continue anyway / -DryRun to only see this report." -ForegroundColor Red
  exit 2
}
if ($gates.Count -and $Force) { Write-Host '[WARN] -Force given: continuing past preflight gates; stages will fail honestly at the first missing prerequisite.' -ForegroundColor Yellow }
if ($script:StaticDefect) { Write-Host '[FAIL] static defect: refusing to run stages.' -ForegroundColor Red; exit 1 }
if (-not $childPwsh) { Write-Host '[FAIL] no powershell/pwsh found to delegate to run_kit_check.ps1.' -ForegroundColor Red; exit 1 }

# --- stage 1+2: delegate validate (+ check) to run_kit_check.ps1 ------------
if ($PlaceholderProxy) {
  $env:MODEL_PROXY_URL = 'http://localhost:4000'
  $env:MODEL_PROXY_KEY = 'dummy-dry-run-key'
}
$runner = Join-Path $script:HarnessDir 'run_kit_check.ps1'
$runnerArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $runner, '-Distro', $Distro, '-PleRepoLinux', $pleRepo, '-EntryLinux', $entry)
if ($ValidateOnly) { $runnerArgs += '-ValidateOnly' }
if ($Force) { $runnerArgs += '-Force' }
Write-Host ''
Write-Host '=== stage: validate/check (delegated to run_kit_check.ps1; env values redacted) ==='
& $childPwsh @runnerArgs
$code = $LASTEXITCODE
if ($code -ne 0) {
  Write-Host "[FAIL] stage=validate/check runner exit=$code - stopped here. Read the stage log it named (~/.cache/plebench/titan-ple/ inside WSL) and UNBLOCK_CHECKLIST.md (g) before changing anything." -ForegroundColor Red
  exit $code
}
Write-Host '[PASS] stage=validate/check'
if ($ValidateOnly -or $SkipCheck) { Write-Host 'Done (validate-only / check skipped). Next: full run without -ValidateOnly.'; exit 0 }
if ($SkipEval) { Write-Host 'Done (eval skipped). Next: .\FIRST_RUN.ps1 (adds wind-diaphragm-shear eval), see FIRST_DEV_TASK.md.'; exit 0 }

# --- stage 3: ONE dev task ----------------------------------------------------
$evalCmd = 'cd "' + $pleRepo + '" && uv run python eval/run.py "' + $entry + '" --env-file ' + $EnvFileLinux + ' --tasks ' + $Task + ' --trials 1'
Write-Host ''
Write-Host "=== stage: eval-one ($Task) ==="
Write-Host "wsl -d $Distro -e bash -lc `"cd `"$pleRepo`" && uv run python eval/run.py `"$entry`" --env-file $EnvFileLinux --tasks $Task --trials 1`""
Write-Host 'expect: Harbor preflight -> download -> build reuse -> trial -> verifier -> normalized score table/results.json; artifacts exported into the entry. Exit 0 ok / 1 unmeasured-or-bad-artifacts / 130 Ctrl-C. [FIRST_DEV_TASK.md sections 2-4]'
& wsl -d $Distro -e bash -lc $evalCmd
$code = $LASTEXITCODE
if ($code -ne 0) {
  Write-Host "[FAIL] stage=eval-one ($Task) exit=$code - stopped here. Classify first (FIRST_DEV_TASK.md section 4): measured-low = harness quality; not-started = proxy/env; unmeasured = Docker/Harbor/network. Logs: runs/titan-ple-<time>/attempt1/jobs/dev/${Task}__<id>/ (harbor.log, agent/serve.log, verifier/)." -ForegroundColor Red
  exit $code
}
Write-Host '[PASS] stage=eval-one'

# --- stage 4: artifacts review (no Docker) ------------------------------------
if (-not $SkipArtifacts) {
  $artCmd = 'cd "' + $pleRepo + '" && uv run python -m kit artifacts "' + $entry + '"'
  Write-Host ''
  Write-Host '=== stage: artifacts review ==='
  Write-Host "wsl -d $Distro -e bash -lc `"cd `"$pleRepo`" && uv run python -m kit artifacts `"$entry`"`""
  Write-Host 'expect: per-task usable/missing lines + warnings; exit 0 = server would accept (warnings ok), 1 = refused. [UNBLOCK (g)4]'
  & wsl -d $Distro -e bash -lc $artCmd
  $code = $LASTEXITCODE
  if ($code -ne 0) {
    Write-Host "[FAIL] stage=artifacts exit=$code - stopped here. See FIRST_DEV_TASK.md section 3 (export layout) and docs/artifacts.md caps." -ForegroundColor Red
    exit $code
  }
  Write-Host '[PASS] stage=artifacts'
}

Write-Host ''
Write-Host 'All requested stages passed. Next: commit harness + artifacts/ together in ~/titan-ple, then re-run full FIRST_RUN (no -SkipEval) to confirm "ready to submit" (UNBLOCK (g)4).'
exit 0
