<#
.SYNOPSIS
  PREPARED install sequence (Docker Desktop + WSL2) for the PLE harness,
  to be run by the USER in one sitting once VT-x is confirmed in Task
  Manager. Encodes UNBLOCK_CHECKLIST.md steps (a)-(d) as an ordered,
  stop-on-first-failure script. Companion: setup_wsl_layout.sh (runs
  INSIDE WSL afterwards). Then: FIRST_RUN.ps1.

.DESCRIPTION
  Modes (pick exactly one; DEFAULT IS DRYRUN):
    -DryRun (default when neither switch is given): prints the full
      numbered plan (exact command, expected output, and failure
      remediation per step, quoted from UNBLOCK_CHECKLIST.md) and runs
      ONLY read-only Windows-side queries: VT-x CIM/Get-ComputerInfo
      (same multi-signal logic as FIRST_RUN.ps1 preflight), presence of
      wsl.exe/winget/docker, DISM feature STATE queries
      (`dism /online /get-featureinfo ...`, query-only), companion
      setup_wsl_layout.sh presence + LF check, parameter safety.
      It invokes NO wsl, NO winget install, NO dism enable, NO docker.
      Exit 0 = static checks clean (today's real blockers such as "no
      Docker yet" are reported as FAIL lines, not hidden); exit 1 = a
      genuine static defect (missing/CRLF companion script, unsafe
      -Distro); exit 2 = both -DryRun and -Execute given.
    -Execute: runs the real steps below. REQUIRES an Administrator
      PowerShell (checked first; non-admin exits 2 with relaunch
      instructions - never auto-elevates). `-DryRun` + `-Execute`
      together exits 2. Exit codes: 0 = all steps done/verified and
      next steps printed; 1 = a step failed (remediation printed,
      stop there); 2 = gate (non-admin, conflicting switches, or
      VT-x explicitly disabled in firmware); 3 = reboot required
      (a Windows feature was newly enabled) - reboot [USER-ONLY],
      then re-run `-Execute` (already-done steps are skipped).
  Steps (Execute, in order; each is idempotent):
    1. WSL2 Windows features: query state of
       Microsoft-Windows-Subsystem-Linux and VirtualMachinePlatform;
       enable only a missing one via
       `dism /online /enable-feature /featurename:<F> /all /norestart`.
       Newly enabled => exit 3 (reboot, re-run).  [UNBLOCK (b)]
    2. Distro: if `wsl -l -v` already shows $Distro at VERSION 2, skip;
       else print `wsl --list --online` (pick the name verbatim,
       TODO-USER if $Distro is not listed) and run
       `wsl --install -d $Distro`, then `wsl --set-default-version 2`
       and `wsl --set-default $Distro`, verified by `wsl -l -v`.
       First-launch Linux username creation is [USER-ONLY]
       interactive and is NOT automated.  [UNBLOCK (b)]
    3. Docker Desktop: if the CLI or Desktop.exe already exists, skip;
       else `winget install --id Docker.DockerDesktop -e
       --accept-package-agreements --accept-source-agreements`.
       Fallback if winget fails/absent: if -DockerInstallerPath was
       supplied, launch that installer (user accepts the license in
       the GUI; keep the default WSL 2 based engine); otherwise stop
       with a TODO-USER note (UNBLOCK (c) records no direct-download
       URL - download Docker Desktop for Windows from Docker's
       official site; do not guess a deep link).  [UNBLOCK (c)]
    4. Docker Desktop GUI settings [USER-ONLY, printed checklist]:
       General = WSL 2 based engine on; Resources > WSL Integration
       on for $Distro; >=6 CPUs / 16.25 GB RAM. The script then
       starts Docker Desktop (if found) and polls `docker version`
       for up to -DockerWaitSeconds; if the daemon never comes up it
       stops (exit 1) with the GUI remediation - re-run -Execute
       after fixing the settings.  [UNBLOCK (c)]
    5. Verify Windows side: `docker version`, then
       `docker run --rm hello-world` (expect "Hello from Docker!").
    6. Verify WSL side (the one `kit` actually uses):
       `wsl -d $Distro -e bash -lc "docker --version && docker info
       --format '{{.ServerVersion}}' && docker run --rm hello-world"`.
    7. Print next steps: inside WSL run setup_wsl_layout.sh, then
       back on Windows: .\FIRST_RUN.ps1 -DryRun, then .\FIRST_RUN.ps1.
  This script installs NOTHING in DryRun and never touches BIOS,
  HF/GCP credentials, or the harness entry itself.

.EXAMPLE
  .\INSTALL_DOCKER_WSL.ps1            # DryRun plan (default)
  .\INSTALL_DOCKER_WSL.ps1 -DryRun
.EXAMPLE
  # Administrator PowerShell, after Task Manager confirms
  # Performance > CPU > Virtualization: Enabled:
  .\INSTALL_DOCKER_WSL.ps1 -Execute
  .\INSTALL_DOCKER_WSL.ps1 -Execute -Distro Ubuntu-24.04
  .\INSTALL_DOCKER_WSL.ps1 -Execute -DockerInstallerPath 'C:\Users\<you>\Downloads\Docker Desktop Installer.exe'
#>
[CmdletBinding()]
param(
  [string]$Distro = 'Ubuntu',
  [string]$DockerInstallerPath = '',
  [int]$DockerWaitSeconds = 180,
  [switch]$DryRun,
  [switch]$Execute
)

$ErrorActionPreference = 'Continue'
$script:HarnessDir = $PSScriptRoot
if (-not $script:HarnessDir) { $script:HarnessDir = (Get-Location).Path }

# --- mode gate ---------------------------------------------------------------
if ($DryRun -and $Execute) {
  Write-Host '[FAIL] -DryRun and -Execute are mutually exclusive. Re-run with only one (default with neither is -DryRun).' -ForegroundColor Red
  exit 2
}
$script:Mode = if ($Execute) { 'EXECUTE' } else { 'DRYRUN' }

function Test-IsAdmin {
  $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
  $principal = New-Object Security.Principal.WindowsPrincipal($identity)
  return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}
$script:IsAdmin = Test-IsAdmin
if ($script:Mode -eq 'EXECUTE' -and -not $script:IsAdmin) {
  Write-Host '[FAIL] -Execute requires an Administrator PowerShell. Close this window, right-click Windows PowerShell > Run as administrator, then re-run: .\INSTALL_DOCKER_WSL.ps1 -Execute' -ForegroundColor Red
  Write-Host 'Nothing was changed. (Use -DryRun - no admin needed - to only see the plan.)'
  exit 2
}

$script:Results = @()
$script:StaticDefect = $false

function Add-Result {
  param([string]$Status, [string]$Requirement, [string]$Evidence, [string]$Remediation = '')
  $script:Results += [pscustomobject]@{ Status = $Status; Requirement = $Requirement; Evidence = $Evidence; Remediation = $Remediation }
  $color = switch ($Status) { 'PASS' { 'Green' } 'FAIL' { 'Red' } 'WARN' { 'Yellow' } 'PLAN' { 'Cyan' } default { 'Gray' } }
  Write-Host ("[{0}] {1} - {2}" -f $Status, $Requirement, $Evidence) -ForegroundColor $color
  if ($Remediation -and $Status -ne 'PASS') { Write-Host "       fix: $Remediation" }
}

function Get-FeatureState {
  # QUERY-ONLY: dism /get-featureinfo never enables anything. Returns the
  # State value ('Enabled'/'Disabled'/...) or $null if the query failed
  # (commonly: needs elevation, or DISM unavailable). Safe in DryRun.
  param([string]$Feature)
  try {
    $out = (& dism.exe /online /get-featureinfo "/featurename:$Feature" /norestart 2>&1 | Out-String)
    if ($LASTEXITCODE -ne 0) { return $null }
    $m = [regex]::Match($out, '(?m)^State\s*:\s*(\S+)')
    if ($m.Success) { return $m.Groups[1].Value }
    return $null
  } catch { return $null }
}

function Invoke-Checked {
  # EXECUTE-mode only: print the exact command, run it, stop on failure.
  param([string]$Step, [string]$Expected, [scriptblock]$Action)
  Write-Host ''
  Write-Host "--- step: $Step ---"
  Write-Host "expect: $Expected"
  & $Action
  $code = $LASTEXITCODE
  if ($code -ne 0 -and $code -ne 3010) {
    Add-Result 'FAIL' $Step "command exit=$code" 'See the command output above and the remediation in the plan (UNBLOCK_CHECKLIST.md). Fix it, then re-run -Execute (completed steps are skipped).'
    exit 1
  }
  if ($code -eq 3010) { Write-Host '[INFO] exit 3010 = success, reboot required (handled by caller).' }
  Add-Result 'PASS' $Step "command exit=$code"
}

# --- parameter safety (static defect if unsafe, both modes) ------------------
$distroOk = ($Distro -match '^[A-Za-z0-9._-]+$')
if (-not $distroOk) { $script:StaticDefect = $true }

Write-Host "=== INSTALL_DOCKER_WSL plan/sequence (mode=$($script:Mode), distro=$Distro, admin=$($script:IsAdmin)) ==="
if ($script:Mode -eq 'DRYRUN') { Write-Host '[DRYRUN] read-only queries + plan only - NO wsl/winget/dism-enable/docker will be invoked. To really install: Administrator PowerShell, then -Execute.' -ForegroundColor Cyan }

# --- preflight: read-only queries (both modes; same VT logic as FIRST_RUN) ---
Write-Host ''
Write-Host '=== preflight (read-only) ==='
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
$vtFix = 'UNBLOCK_CHECKLIST.md (a): enter BIOS/UEFI (Dell F2 Security, HP Esc/F10 Advanced-VTx, Lenovo F1/F2, ASUS/MSI Del Advanced-CPU SVM, Acer F2 Main, Gigabyte Del), enable Intel Virtualization Technology / SVM Mode, Save & Exit (F10), reboot, then verify Task Manager > Performance > CPU > Virtualization: Enabled. Do not install Docker/WSL until then.'
if ($vtYes -and -not $vtNo) { Add-Result 'PASS' 'VT-x/SVM firmware virtualization' $vtEvidenceText }
elseif ($vtNo -and -not $vtYes) { Add-Result 'FAIL' 'VT-x/SVM firmware virtualization' $vtEvidenceText $vtFix }
elseif ($vtYes -and $vtNo) { Add-Result 'WARN' 'VT-x/SVM firmware virtualization (conflicting signals)' $vtEvidenceText 'Trust Task Manager > Performance > CPU > Virtualization and `systeminfo`. Checklist (a).'
}
else { Add-Result 'WARN' 'VT-x/SVM firmware virtualization (indeterminate)' $vtEvidenceText "Could not confirm from Windows APIs; USER must confirm Task Manager > Performance > CPU > Virtualization: Enabled before -Execute. $vtFix" }
$vtFailed = ($script:Results[-1].Status -eq 'FAIL')

$wslPresent = [bool](Get-Command wsl -ErrorAction SilentlyContinue)
if ($wslPresent) { Add-Result 'PASS' 'wsl.exe present' "found on PATH$($(if ($script:Mode -eq 'DRYRUN') { '; DryRun does not start it' } else { '; will query state in step 2' }))" }
else { Add-Result 'FAIL' 'wsl.exe present' 'wsl.exe not found on PATH' 'UNBLOCK_CHECKLIST.md (b): step 1 of this script (feature enable, admin) is exactly the repair; if wsl.exe is still missing afterwards, run `wsl --install` from Administrator PowerShell and reboot [USER-ONLY].' }

$wingetPresent = [bool](Get-Command winget -ErrorAction SilentlyContinue)
$dockerCmd = Get-Command docker -ErrorAction SilentlyContinue
$dockerExe = Test-Path 'C:\Program Files\Docker\Docker\Docker Desktop.exe'
if ($wingetPresent) { Add-Result 'PASS' 'winget present (Docker install path)' 'winget found on PATH' }
else { Add-Result 'FAIL' 'winget present (Docker install path)' 'winget not found on PATH' 'Install/update App Installer from the Microsoft Store [USER-ONLY], or supply -DockerInstallerPath to this script with an installer you downloaded from Docker official site (TODO-USER: no direct URL is recorded in harness docs).' }
# winget absence alone is not a static defect of the harness; it only gates step 3.
if ($dockerCmd -or $dockerExe) { Add-Result 'PASS' 'Docker (presence)' "docker CLI=$([bool]$dockerCmd), DockerDesktop.exe=$dockerExe (step 3 will skip install; daemon verified in steps 4-6)" }
else { Add-Result 'FAIL' 'Docker (presence)' 'no docker CLI on PATH and no Docker Desktop.exe under Program Files (expected today)' 'UNBLOCK_CHECKLIST.md (c): step 3 installs Docker Desktop (winget Docker.DockerDesktop, WSL 2 engine default), step 4 = GUI settings (WSL Integration on for distro, >=6 CPUs/16.25 GB), steps 5-6 verify hello-world in PowerShell AND WSL. kit check needs a LOCAL daemon (remote DOCKER_HOST unsupported).' }

$featureStates = @{}
foreach ($f in @('Microsoft-Windows-Subsystem-Linux', 'VirtualMachinePlatform')) {
  $st = Get-FeatureState $f
  $featureStates[$f] = $st
  if ($st -eq 'Enabled') { Add-Result 'PASS' "Windows feature $f" 'State: Enabled (dism query-only)' }
  elseif ($st) { Add-Result 'FAIL' "Windows feature $f" "State: $st (dism query-only)" 'UNBLOCK_CHECKLIST.md (b): in -Execute (admin) this script enables it via dism /enable-feature /all /norestart, then asks for a reboot (exit 3) and re-run.' }
  else { Add-Result 'WARN' "Windows feature $f" 'state query returned nothing (DISM online query usually needs elevation)' 'Re-check inside the elevated -Execute run; step 1 there re-queries and enables only what is missing. [UNBLOCK (b)]' }
}

$shPath = Join-Path $script:HarnessDir 'setup_wsl_layout.sh'
if (-not (Test-Path $shPath)) {
  Add-Result 'FAIL' 'companion setup_wsl_layout.sh' "missing: $shPath" 'Restore setup_wsl_layout.sh next to this script (same ple_harness folder) and re-run.'
  $script:StaticDefect = $true
} else {
  $shText = [IO.File]::ReadAllText($shPath)
  if ($shText.Contains("`r`n")) {
    Add-Result 'FAIL' 'companion setup_wsl_layout.sh line endings' 'CRLF found - bash inside WSL will break on this file' 'Convert the .sh to LF-only (e.g. in Git: core.autocrlf=input / .gitattributes eol=lf) and re-run. [UNBLOCK (d)]'
    $script:StaticDefect = $true
  } else { Add-Result 'PASS' 'companion setup_wsl_layout.sh' "$shPath present, LF-only" }
}
if (-not $distroOk) { Add-Result 'FAIL' 'parameter -Distro' "unsafe value: $Distro" 'Use a plain distro name from `wsl --list --online`, e.g. -Distro Ubuntu or -Distro Ubuntu-24.04 (letters/digits/dot/underscore/hyphen only).' }

# --- the plan (printed in both modes; exact commands, expected, remediation) -
Write-Host ''
Write-Host '=== PLAN (exact commands a -Execute run will use; stop-on-first-failure) ==='
$plan = @(
  @{ N = '1'; T = 'WSL2 Windows features (admin)'; C = "dism /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart  AND  dism /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart  (each only if query-only state is not Enabled; 3010 counts as success)"; E = 'exit 0/3010; a newly enabled feature => this script exits 3: REBOOT [USER-ONLY], re-run -Execute'; F = 'UNBLOCK (b): if a feature still will not start afterwards, from admin PowerShell `wsl --update`, then `wsl --shutdown` and retry `wsl -l -v`.' },
  @{ N = '2'; T = "Distro $Distro (WSL2)"; C = "wsl --list --verbose (skip install if $Distro already VERSION 2); else wsl --list --online (pick name verbatim) + wsl --install -d $Distro; then wsl --set-default-version 2; wsl --set-default $Distro; verify wsl -l -v"; E = "wsl -l -v shows $Distro VERSION 2 (STATE Running after first start); first-launch Linux username/password prompt is [USER-ONLY] interactive - complete it manually, then re-run -Execute"; F = "UNBLOCK (b): if $Distro is not in ``wsl --list --online``, re-run with -Distro <verbatim name, TODO-USER>. If still errors: ``wsl --update`` (admin) + ``wsl --shutdown`` + start again." },
  @{ N = '3'; T = 'Docker Desktop install (skip if already present)'; C = 'winget install --id Docker.DockerDesktop -e --accept-package-agreements --accept-source-agreements'; E = 'exit 0 and C:\Program Files\Docker\Docker\Docker Desktop.exe appears (may prompt license/reboot - accept [USER-ONLY], keep default WSL 2 based engine)'; F = 'UNBLOCK (c) + TODO-USER fallback (no direct-download URL recorded in harness docs - do not guess one): supply -DockerInstallerPath <path to an installer you downloaded from Docker official site>; the script launches it and you accept the license in the GUI. If winget is the failure, also try: winget search Docker.DockerDesktop' },
  @{ N = '4'; T = 'Docker Desktop GUI settings [USER-ONLY] + daemon up'; C = "Docker Desktop > Settings: General = WSL 2 based engine ON; Resources > WSL Integration ON for $Distro; Resources > CPU/Memory >= 6 CPUs / 16.25 GB. Script then starts Docker Desktop.exe and polls: docker version (up to -DockerWaitSeconds)"; E = 'docker version exits 0 showing client+server (whale icon steady / "engine running")'; F = 'UNBLOCK (c): if daemon never comes up - open Docker Desktop GUI, confirm WSL 2 engine + integration toggle, wait for engine running, then re-run -Execute (steps already done are skipped).' },
  @{ N = '5'; T = 'Verify Docker (Windows)'; C = 'docker version; docker run --rm hello-world'; E = 'server version printed; "Hello from Docker!"'; F = 'UNBLOCK (c): Docker Desktop not running, or install still pending a reboot - reboot [USER-ONLY] if the installer asked, start Docker Desktop, re-run -Execute.' },
  @{ N = '6'; T = 'Verify Docker (inside WSL - the one kit uses)'; C = "wsl -d $Distro -e bash -lc `"docker --version && docker info --format '{{.ServerVersion}}' && docker run --rm hello-world`""; E = '"Hello from Docker!" from inside WSL (socket /var/run/docker.sock via WSL Integration)'; F = "UNBLOCK (c): WSL Integration for $Distro is OFF, or distro started before integration was enabled - toggle it ON, then from PowerShell ``wsl --shutdown``, reopen distro, re-run -Execute." },
  @{ N = '7'; T = 'Next: WSL layout, then first run'; C = 'INSIDE WSL: bash setup_wsl_layout.sh <path-to-ple_harness>   (see that script; creates ~/ple + ~/titan-ple, uv, Harbor)   THEN Windows: .\FIRST_RUN.ps1 -DryRun  ->  .\FIRST_RUN.ps1'; E = 'setup script ends with kit-models smoke (11 google-cloud models); FIRST_RUN DryRun shows Docker PASS; real FIRST_RUN runs validate -> check -> wind-diaphragm-shear -> artifacts'; F = 'If FIRST_RUN DryRun still FAILs HF/Vertex those are separate USER-ONLY steps (UNBLOCK (e)/(f)) and do not block validate; Docker FAIL there means step 6 above is not actually green.' }
)
foreach ($p in $plan) {
  Write-Host (" {0}. {1}" -f $p.N, $p.T) -ForegroundColor Cyan
  Write-Host "    cmd   : $($p.C)"
  Write-Host "    expect: $($p.E)"
  Write-Host "    if-fail: $($p.F)"
}

$nPass = @($script:Results | Where-Object Status -eq 'PASS').Count
$nFail = @($script:Results | Where-Object Status -eq 'FAIL').Count
$nWarn = @($script:Results | Where-Object Status -eq 'WARN').Count
Write-Host ''
Write-Host "preflight summary: PASS=$nPass FAIL=$nFail WARN=$nWarn (mode=$($script:Mode))"

if ($script:Mode -eq 'DRYRUN') {
  if ($script:StaticDefect) {
    Write-Host '[FAIL] DRYRUN found a static defect (see FAIL lines above). Nothing was changed.' -ForegroundColor Red
    exit 1
  }
  Write-Host "DRYRUN RESULT: PLAN_OK_WITH_BLOCKERS pass=$nPass fail=$nFail warn=$nWarn - plan printed above; real install is gated by the FAIL/WARN lines (fix per remediation; VT-x: USER confirms Task Manager first; then Administrator PowerShell + -Execute). No wsl/winget/dism-enable/docker was invoked (DISM query-only only)." -ForegroundColor Cyan
  exit 0
}

# ============================ EXECUTE MODE ====================================
if ($script:StaticDefect) { Write-Host '[FAIL] static defect: refusing to run steps.' -ForegroundColor Red; exit 1 }
if ($vtFailed) {
  Write-Host "[FAIL] VT-x/SVM is explicitly DISABLED in firmware - refusing to install. $vtFix" -ForegroundColor Red
  exit 2
}
if ($vtYes -ne $true) { Write-Host '[WARN] VT-x not positively confirmed by CIM/systeminfo signals; USER must have confirmed Task Manager > Performance > CPU > Virtualization: Enabled. Continuing - WSL steps will fail honestly if it is off.' -ForegroundColor Yellow }

# step 1: Windows features
$needsReboot = $false
foreach ($f in @('Microsoft-Windows-Subsystem-Linux', 'VirtualMachinePlatform')) {
  $st = Get-FeatureState $f
  if ($st -eq 'Enabled') { Add-Result 'PASS' "step1 feature $f" 'already Enabled - skipped' }
  else {
    Write-Host ''
    Write-Host "--- step 1: enable feature $f (state was: $(if ($st) { $st } else { 'unknown' })) ---"
    Write-Host "dism.exe /online /enable-feature /featurename:$f /all /norestart"
    Write-Host 'expect: "The operation completed successfully" (exit 0, or 3010 = reboot required)'
    & dism.exe /online /enable-feature "/featurename:$f" /all /norestart
    $code = $LASTEXITCODE
    if ($code -eq 0 -or $code -eq 3010) { $needsReboot = $true; Add-Result 'PASS' "step1 feature $f" "enable exit=$code (reboot will be requested)" }
    else { Add-Result 'FAIL' "step1 feature $f" "dism exit=$code" 'UNBLOCK (b): re-run from Administrator PowerShell; read the DISM error above; if DISM reports corruption run `DISM /Online /Cleanup-Image /RestoreHealth` then re-run -Execute.'; exit 1 }
  }
}
if ($needsReboot) {
  Write-Host ''
  Write-Host '[REBOOT-REQUIRED] A Windows feature was newly enabled. REBOOT Windows [USER-ONLY], then re-run: .\INSTALL_DOCKER_WSL.ps1 -Execute (already-enabled features and later skipped steps make the re-run idempotent). Order reminder: reboot (if VT-x was newly enabled in BIOS or a feature was just enabled) -> this script -Execute -> setup_wsl_layout.sh inside WSL -> FIRST_RUN.ps1.' -ForegroundColor Yellow
  exit 3
}

# step 2: distro
Write-Host ''
Write-Host "--- step 2: distro $Distro ---"
Write-Host "wsl --list --verbose"
Write-Host "expect: $Distro listed with VERSION 2 (if present, install is skipped)"
$wslList = ''
try { $wslList = (& wsl --list --verbose 2>&1 | Out-String) } catch { $wslList = '' }
Write-Host $wslList
$hasDistroV2 = ($wslList -match [regex]::Escape($Distro)) -and ($wslList -match '2\s*$' -or $wslList -match '\s2\s')
if (-not $hasDistroV2) {
  Write-Host "Distro $Distro at VERSION 2 not found. Available online (pick the exact $Distro name verbatim - TODO-USER if yours differs):"
  Invoke-Checked -Step 'step2 wsl --list --online' 'distro names printed; choose yours verbatim' { & wsl --list --online }
  Invoke-Checked -Step "step2 wsl --install -d $Distro" 'install completes; first launch may create the Linux user [USER-ONLY interactive]; a reboot prompt is possible' { & wsl --install -d $Distro }
  Write-Host '[USER-ONLY] If a Linux username/password prompt appears (first launch), complete it in the distro window, then continue - this script does not create distro credentials.'
}
Invoke-Checked -Step 'step2 wsl --set-default-version 2' 'Default version set to 2' { & wsl --set-default-version 2 }
Invoke-Checked -Step "step2 wsl --set-default $Distro" 'Default distribution set' { & wsl --set-default $Distro }
Write-Host ''
Write-Host "--- step 2 verify: wsl -l -v ---"
Write-Host 'expect: VERSION 2 for $Distro'
try { & wsl -l -v } catch { Write-Host $_.Exception.Message }
$wslList2 = ''
try { $wslList2 = (& wsl --list --verbose 2>&1 | Out-String) } catch { $wslList2 = '' }
if (-not (($wslList2 -match [regex]::Escape($Distro)) -and ($wslList2 -match '\s2(\s|$)'))) {
  Add-Result 'FAIL' 'step2 verify wsl -l -v' "$Distro VERSION 2 not confirmed" 'UNBLOCK (b): run `wsl --update` (admin PowerShell), then `wsl --shutdown`, start the distro once (complete first-launch user creation [USER-ONLY]), and re-run -Execute. If VT-x is actually off, WSL fails here - see step (a).'
  exit 1
}
Add-Result 'PASS' 'step2 verify wsl -l -v' "$Distro is VERSION 2"

# step 3: Docker Desktop install
$dockerCmdNow = Get-Command docker -ErrorAction SilentlyContinue
$dockerExeNow = Test-Path 'C:\Program Files\Docker\Docker\Docker Desktop.exe'
if ($dockerCmdNow -or $dockerExeNow) {
  Add-Result 'PASS' 'step3 Docker Desktop' "already present (CLI=$([bool]$dockerCmdNow), exe=$dockerExeNow) - install skipped"
} else {
  $installed = $false
  if ($wingetPresent) {
    Write-Host ''
    Write-Host '--- step 3: winget install Docker.DockerDesktop ---'
    Write-Host 'winget install --id Docker.DockerDesktop -e --accept-package-agreements --accept-source-agreements'
    Write-Host 'expect: Successfully installed (GUI license/reboot prompts are [USER-ONLY]; keep the default WSL 2 based engine)'
    & winget install --id Docker.DockerDesktop -e --accept-package-agreements --accept-source-agreements
    $code = $LASTEXITCODE
    if ($code -eq 0) { $installed = $true; Add-Result 'PASS' 'step3 winget Docker.DockerDesktop' 'winget exit=0' }
    else { Add-Result 'FAIL' 'step3 winget Docker.DockerDesktop' "winget exit=$code" 'Fallback below (installer path) or TODO-USER manual download - see plan step 3.' }
  } else { Add-Result 'FAIL' 'step3 winget Docker.DockerDesktop' 'winget absent' 'Fallback below (installer path) or TODO-USER manual download - see plan step 3.' }
  if (-not $installed) {
    if ($DockerInstallerPath -and (Test-Path $DockerInstallerPath)) {
      Write-Host ''
      Write-Host "--- step 3 fallback: launch supplied installer: $DockerInstallerPath ---"
      Write-Host 'expect: Docker Desktop installer GUI opens [USER-ONLY: accept license, keep default WSL 2 based engine, reboot if asked]; no silent switches are used'
      Start-Process -FilePath $DockerInstallerPath -Verb RunAs -Wait
      $installed = $true
    } else {
      Add-Result 'FAIL' 'step3 Docker Desktop install' 'winget path failed/absent and no -DockerInstallerPath supplied' 'TODO-USER: download Docker Desktop for Windows from Docker official site (harness docs record no direct URL - do not guess), then re-run: .\INSTALL_DOCKER_WSL.ps1 -Execute -DockerInstallerPath <path-to-installer>. [UNBLOCK (c)]'
      exit 1
    }
  }
  $dockerCmdNow = Get-Command docker -ErrorAction SilentlyContinue
  $dockerExeNow = Test-Path 'C:\Program Files\Docker\Docker\Docker Desktop.exe'
  if (-not ($dockerCmdNow -or $dockerExeNow)) {
    Add-Result 'FAIL' 'step3 post-install presence check' 'neither docker CLI nor Docker Desktop.exe found after install' 'Install may still be pending a reboot: reboot [USER-ONLY] if prompted, then re-run -Execute (this step is skipped once present). [UNBLOCK (c)]'
    exit 1
  }
}

# step 4: GUI settings checklist + daemon up
Write-Host ''
Write-Host '--- step 4: Docker Desktop GUI settings [USER-ONLY] ---'
Write-Host "Open Docker Desktop > Settings and confirm BEFORE relying on steps 5-6:"
Write-Host '  General > "Use the WSL 2 based engine" = ON (installer default)'
Write-Host "  Resources > WSL Integration = ON for distro '$Distro'"
Write-Host '  Resources > CPU/Memory >= 6 CPUs / 16.25 GB RAM (upstream minimum for largest task + serve stack)'
Write-Host '[UNBLOCK (c)]'
$desktopExe = 'C:\Program Files\Docker\Docker\Docker Desktop.exe'
if (Test-Path $desktopExe) {
  Write-Host "Starting Docker Desktop (if not already running): $desktopExe"
  try { Start-Process -FilePath $desktopExe | Out-Null } catch { Write-Host "[WARN] could not start Docker Desktop automatically: $($_.Exception.Message) - start it from the Start menu [USER-ONLY]." }
}
Write-Host "Polling 'docker version' for up to $DockerWaitSeconds s ..."
$deadline = (Get-Date).AddSeconds($DockerWaitSeconds)
$daemonUp = $false
while ((Get-Date) -lt $deadline) {
  & docker version *> $null
  if ($LASTEXITCODE -eq 0) { $daemonUp = $true; break }
  Start-Sleep -Seconds 5
}
if (-not $daemonUp) {
  Add-Result 'FAIL' 'step4 Docker daemon' "docker version still failing after $DockerWaitSeconds s" 'UNBLOCK (c): open Docker Desktop GUI, confirm Settings (WSL 2 engine ON, WSL Integration ON for $Distro, Apply & Restart), wait for "engine running" (whale icon steady), then re-run -Execute. If an installer reboot is pending, reboot first [USER-ONLY].'
  exit 1
}
Add-Result 'PASS' 'step4 Docker daemon' 'docker version client+server OK'

# steps 5-6: verify both sides
Invoke-Checked -Step 'step5 docker version (Windows)' 'Client and Server sections printed' { & docker version }
Invoke-Checked -Step 'step5 docker run --rm hello-world (Windows)' 'Hello from Docker!' { & docker run --rm hello-world }
Write-Host ''
Write-Host "--- step 6: verify inside WSL ($Distro) ---"
Write-Host "wsl -d $Distro -e bash -lc `"docker --version && docker info --format '{{.ServerVersion}}' && docker run --rm hello-world`""
Write-Host 'expect: docker version + server version + Hello from Docker! (WSL Integration socket)'
& wsl -d $Distro -e bash -lc "docker --version && docker info --format '{{.ServerVersion}}' && docker run --rm hello-world"
$code6 = $LASTEXITCODE
if ($code6 -ne 0) {
  Add-Result 'FAIL' 'step6 docker inside WSL' "exit=$code6" 'UNBLOCK (c): in Docker Desktop Settings > Resources > WSL Integration enable $Distro, Apply & Restart; from PowerShell run `wsl --shutdown`, reopen the distro and re-run -Execute (steps 1-5 are skipped/re-verified quickly).'
  exit 1
}
Add-Result 'PASS' 'step6 docker inside WSL' 'docker works inside WSL (hello-world)'

Write-Host ''
Write-Host '=== ALL INSTALL STEPS PASSED ==='
Write-Host 'Exact user order from here:'
Write-Host ' 1. (only if you rebooted for BIOS VT-x or a newly enabled feature) you are already past it - do not reboot again unless Docker asked.'
Write-Host " 2. Inside WSL ($Distro): copy setup_wsl_layout.sh into your Linux home, then: bash ~/setup_wsl_layout.sh <path-to-ple_harness>   (creates ~/ple + ~/titan-ple, uv, Harbor; see script header)"
Write-Host ' 3. Back on Windows PowerShell: .\FIRST_RUN.ps1 -DryRun   (expect Docker PASS now)'
Write-Host ' 4. .\FIRST_RUN.ps1   (validate -> check -> wind-diaphragm-shear -> artifacts; HF_TOKEN=UNBLOCK (e) and Vertex proxy=UNBLOCK (f) still gate eval/full-check and are [USER-ONLY])'
exit 0
