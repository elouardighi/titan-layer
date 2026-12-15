<#
.SYNOPSIS
  Runs the PLE kit validate + check stages inside WSL2, stopping at the
  first failing stage. See UNBLOCK_CHECKLIST.md for the full manual steps.

.DESCRIPTION
  0. Preflight (Windows side): warns via Get-ComputerInfo HyperVRequirements
     if firmware virtualization is disabled (the current known blocker).
     Use -Force to continue anyway; otherwise the script exits 2 there.
  1. Stage "validate": wsl -d <Distro> -e bash -lc "cd <ple-repo> && uv run python -m kit validate <entry>"
  2. Stage "check" (skipped with -ValidateOnly):
     wsl -d <Distro> -e bash -lc "export MODEL_PROXY_URL=... ; cd <ple-repo> && uv run python -m kit check <entry>"

  Env placeholders are TODO by design: MODEL_PROXY_URL / MODEL_PROXY_KEY
  come from $env:MODEL_PROXY_URL / $env:MODEL_PROXY_KEY and default to the
  literal string 'TODO_SET_ME' when unset. Note (UNBLOCK_CHECKLIST.md (f)):
  'TODO_SET_ME' as a URL fails the kit's stage-2 url_problem() check, while
  'http://localhost:4000' + any single-line dummy key passes stage 2 but
  still fails honestly at the later Docker model-probe stage unless a real
  kit/model_proxy (Vertex AI) is listening. HF_TOKEN is passed through only
  if already set in $env (kit check itself does not need it).

  Linux paths default to $HOME/ple (bench repo clone) and $HOME/titan-ple
  (entry copy) inside WSL. Override with -PleRepoLinux / -EntryLinux or the
  $env:PLE_REPO_LINUX / $env:PLE_ENTRY_LINUX variables. '~/...' is accepted
  and rewritten to '$HOME/...' for bash.

.EXAMPLE
  $env:MODEL_PROXY_URL = 'http://localhost:4000'
  $env:MODEL_PROXY_KEY = '<key given to kit/model_proxy/start.sh>'
  .\run_kit_check.ps1
#>
[CmdletBinding()]
param(
  [string]$Distro = 'Ubuntu',
  [string]$PleRepoLinux = '',
  [string]$EntryLinux = '',
  [switch]$ValidateOnly,
  [switch]$Force
)

$ErrorActionPreference = 'Continue'

function Resolve-LinuxPath {
  param([string]$Value, [string]$EnvValue, [string]$Fallback)
  if ($Value) { return $Value }
  if ($EnvValue) { return $EnvValue }
  return $Fallback
}

function Normalize-HomePath {
  param([string]$PathValue)
  if ($PathValue.StartsWith('~/')) {
    return '$HOME/' + $PathValue.Substring(2)
  }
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

function Invoke-WslStage {
  param(
    [Parameter(Mandatory = $true)][string]$Stage,
    [Parameter(Mandatory = $true)][string]$Label,
    [Parameter(Mandatory = $true)][string]$LinuxCommand
  )
  Write-Host ''
  Write-Host "=== stage: $Stage - $Label ==="
  Write-Host "wsl -d $Distro -e bash -lc ..." '(env exports redacted)'
  & wsl -d $Distro -e bash -lc $LinuxCommand
  $code = $LASTEXITCODE
  if ($code -ne 0) {
    Write-Host "[FAIL] stage=$Stage ($Label) wsl exit=$code - stopped here. See the stage log above and UNBLOCK_CHECKLIST.md (logs in ~/.cache/plebench/<name>/ inside WSL)." -ForegroundColor Red
    exit $code
  }
  Write-Host "[PASS] stage=$Stage ($Label)"
}

# --- Resolve Linux paths (TODO defaults: adjust to your WSL layout) -------
$pleRepo = Normalize-HomePath (Resolve-LinuxPath $PleRepoLinux $env:PLE_REPO_LINUX '$HOME/ple')
$entry = Normalize-HomePath (Resolve-LinuxPath $EntryLinux $env:PLE_ENTRY_LINUX '$HOME/titan-ple')
Assert-SafeLinuxPath 'PleRepoLinux' $pleRepo
Assert-SafeLinuxPath 'EntryLinux' $entry

# --- Env placeholders (TODO: set $env:MODEL_PROXY_URL / $env:MODEL_PROXY_KEY) ---
$modelProxyUrl = $env:MODEL_PROXY_URL
if (-not $modelProxyUrl) { $modelProxyUrl = 'TODO_SET_ME' }
$modelProxyKey = $env:MODEL_PROXY_KEY
if (-not $modelProxyKey) { $modelProxyKey = 'TODO_SET_ME' }
Assert-SafeEnvValue 'MODEL_PROXY_URL' $modelProxyUrl
Assert-SafeEnvValue 'MODEL_PROXY_KEY' $modelProxyKey

$envPrefix = 'export MODEL_PROXY_URL="' + $modelProxyUrl + '" MODEL_PROXY_KEY="' + $modelProxyKey + '"; '
if ($env:HF_TOKEN) {
  Assert-SafeEnvValue 'HF_TOKEN' $env:HF_TOKEN
  $envPrefix = $envPrefix + 'export HF_TOKEN="' + $env:HF_TOKEN + '"; '
}

# --- Preflight: firmware virtualization (must be fixed in BIOS first) -----
Write-Host '=== preflight: virtualization (Get-ComputerInfo HyperVRequirements) ==='
$virtStatus = 'unknown'
try {
  $info = Get-ComputerInfo -Property HyperVRequirements -ErrorAction Stop
  $reqLines = @($info.HyperVRequirements)
  foreach ($line in $reqLines) { Write-Host "  $line" }
  $reqText = ($reqLines -join "`n")
  if ($reqText -match 'Virtualization Enabled In Firmware:\s*Yes') {
    $virtStatus = 'enabled'
  } elseif ($reqText -match 'Virtualization Enabled In Firmware:\s*No') {
    $virtStatus = 'disabled'
  }
} catch {
  Write-Warning "Could not determine HyperVRequirements ($($_.Exception.Message)). Verify manually: Task Manager > Performance > CPU > Virtualization."
}

# Fallback (found 2026-12-15): Get-ComputerInfo -Property HyperVRequirements
# returns a blank string on some hosts, leaving $virtStatus 'unknown' even
# when firmware virtualization is enabled. CIM is the second signal;
# systeminfo ("Virtualization Enabled In Firmware: Yes") is the third.
if ($virtStatus -eq 'unknown') {
  try {
    $cpuInfo = Get-CimInstance Win32_Processor -ErrorAction Stop | Select-Object -First 1
    if ($null -ne $cpuInfo.VirtualizationFirmwareEnabled) {
      Write-Host "  CIM Win32_Processor.VirtualizationFirmwareEnabled: $($cpuInfo.VirtualizationFirmwareEnabled) (fallback signal)"
      if ($cpuInfo.VirtualizationFirmwareEnabled) { $virtStatus = 'enabled' } else { $virtStatus = 'disabled' }
    }
  } catch {
    Write-Warning "CIM fallback for virtualization state failed ($($_.Exception.Message)). Verify manually: Task Manager > Performance > CPU > Virtualization."
  }
}

if ($virtStatus -eq 'disabled') {
  Write-Warning 'Firmware virtualization is DISABLED: WSL2/Docker cannot start. Enable VT-x/SVM in BIOS first (UNBLOCK_CHECKLIST.md step (a); verify in Task Manager > Performance > CPU > Virtualization: Enabled). Re-run with -Force to continue anyway.'
  if (-not $Force) { exit 2 }
} elseif ($virtStatus -ne 'enabled') {
  Write-Warning 'Virtualization state could not be confirmed as Enabled (see above). Continuing; WSL will fail at the first stage if it is still off.'
}

if (-not (Get-Command wsl -ErrorAction SilentlyContinue)) {
  Write-Host '[FAIL] stage=preflight (wsl) - wsl.exe not found on PATH. Install/repair WSL2 first (UNBLOCK_CHECKLIST.md step (b)).' -ForegroundColor Red
  exit 1
}

if ($modelProxyUrl -eq 'TODO_SET_ME' -or $modelProxyKey -eq 'TODO_SET_ME') {
  Write-Warning 'MODEL_PROXY_URL and/or MODEL_PROXY_KEY is still the TODO_SET_ME placeholder. Stage validate does not need them; stage check will fail its model-settings gate on TODO_SET_ME. For a build-stage dry run set $env:MODEL_PROXY_URL = ''http://localhost:4000'' and any single-line dummy $env:MODEL_PROXY_KEY; a real kit/model_proxy is required to pass the later model probe (UNBLOCK_CHECKLIST.md step (f)).'
}

Write-Host "Distro: $Distro | Ple repo (WSL): $pleRepo | Entry (WSL): $entry"

# --- Stage 1: validate (submission.yaml only, no Docker) ------------------
$validateCmd = $envPrefix + 'cd "' + $pleRepo + '" && uv run python -m kit validate "' + $entry + '"'
Invoke-WslStage -Stage 'validate' -Label 'submission.yaml only (no Docker)' -LinuxCommand $validateCmd

if ($ValidateOnly) {
  Write-Host ''
  Write-Host '[SKIP] stage=check -ValidateOnly was given.'
  exit 0
}

# --- Stage 2: full kit check (Docker build, model probe, smoke, ...) ------
$checkCmd = $envPrefix + 'cd "' + $pleRepo + '" && uv run python -m kit check "' + $entry + '"'
Invoke-WslStage -Stage 'check' -Label 'full kit check (build/model/listen/smoke/mcp/artifacts)' -LinuxCommand $checkCmd

Write-Host ''
Write-Host 'All requested stages passed. Logs are in ~/.cache/plebench/titan-ple/ inside WSL.'
Write-Host 'Next (single dev task + artifacts review): see FIRST_DEV_TASK.md.'
