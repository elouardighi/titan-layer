# Elevated helper (launched via Start-Process -Verb RunAs by q2_chain.ps1):
# formats the EMPTY 43GB FAT32 D: partition (partition 7) as NTFS for model files.
# Guards: must be admin; D: must be partition 7, ~43GB, <1GB used. Writes marker on success.
$ErrorActionPreference = "Continue"
$ROOT = "C:\Users\SAKISAKI\TITAN AI MODUL"
$LOG = "$ROOT\phase4q\Q2-CHAIN-LOG.md"
function Log($m) { $line = "[$(Get-Date -Format 'HH:mm:ss')] [elevated] $m"; $line | Tee-Object -FilePath $LOG -Append }
Log "format helper started"
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { Log "ABORT: not admin"; exit 9 }
$v = Get-Volume -DriveLetter D -ErrorAction Stop
$p = Get-Partition -DriveLetter D -ErrorAction Stop
$usedGB = [math]::Round(($v.Size - $v.SizeRemaining) / 1GB, 3)
$partGB = [math]::Round($p.Size / 1GB, 1)
Log "D: partition=$($p.PartitionNumber) partGB=$partGB fs=$($v.FileSystem) usedGB=$usedGB"
if ($p.PartitionNumber -ne 7 -or $partGB -ne 43 -or $usedGB -gt 1) {
    Log "ABORT: safety guard failed (wrong drive or not empty)"; exit 8
}
Log "Formatting D: NTFS (label MODELS) - contents are empty skeleton dirs only..."
Format-Volume -DriveLetter D -FileSystem NTFS -NewFileSystemLabel "MODELS" -Confirm:$false -Force | Out-Null
$v2 = Get-Volume -DriveLetter D
if ($v2.FileSystem -eq "NTFS") {
    "done $(Get-Date -Format o) fs=NTFS freeGB=$([math]::Round($v2.SizeRemaining/1GB,1))" | Out-File -FilePath "$ROOT\phase4q\d-format-done.txt" -Encoding utf8
    Log "D: NTFS format OK, freeGB=$([math]::Round($v2.SizeRemaining/1GB,1))"
    exit 0
}
Log "ABORT: post-format check failed fs=$($v2.FileSystem)"
exit 7
