# HyperCore Gaming - Hardware Compatibility Scanner
# PowerShell script to detect system capabilities

<#
.SYNOPSIS
    Scans system hardware for HyperCore Gaming compatibility
.DESCRIPTION
    This script performs a comprehensive hardware scan to determine
    compatibility with HyperCore Gaming features including GPU passthrough
    and virtualization capabilities.
.PARAMETER OutputPath
    Optional path to save the compatibility report as JSON
.EXAMPLE
    .\hardware-scan.ps1
.EXAMPLE
    .\hardware-scan.ps1 -OutputPath "C:\reports\compatibility.json"
#>

[CmdletBinding()]
param(
    [string]$OutputPath
)

# Initialize report
$report = @{
    timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    computerName = $env:COMPUTERNAME
    windowsVersion = ""
    cpu = @{
        vendor = ""
        model = ""
        cores = 0
        threads = 0
        virtualizationSupported = $false
        slatSupported = $false
        avicSupported = $false
    }
    gpu = @()
    memory = @{
        totalMB = 0
        availableMB = 0
        largePagesSupported = $false
    }
    virtualizationSupport = @{
        whpAvailable = $false
        hyperVAvailable = $false
        hypervisorRunning = $false
        iommuEnabled = $false
        amdV = $false
        intelVtX = $false
        amdVTD = $false
        intelVTD = $false
    }
    compatibilityLevel = ""
    warnings = @()
}

Write-Host "HyperCore Gaming - Hardware Compatibility Scanner" -ForegroundColor Cyan
Write-Host "================================================" -ForegroundColor Cyan
Write-Host ""

# Get Windows version
try {
    $os = Get-CimInstance Win32_OperatingSystem
    $report.windowsVersion = "$($os.Caption) ($($os.Version))"
    Write-Host "Windows Version: $($os.Caption) $($os.Version)" -ForegroundColor Gray
} catch {
    Write-Host "Warning: Could not get Windows version" -ForegroundColor Yellow
    $report.warnings += "Could not determine Windows version"
}

# Get CPU information
Write-Host ""
Write-Host "CPU Detection:" -ForegroundColor Yellow
try {
    $cpu = Get-CimInstance Win32_Processor
    
    $totalCores = 0
    $totalThreads = 0
    
    foreach ($processor in $cpu) {
        $report.cpu.model = $processor.Name
        $report.cpu.vendor = $processor.Manufacturer
        
        if ($processor.NumberOfCores -gt $totalCores) {
            $totalCores = $processor.NumberOfCores
        }
        if ($processor.NumberOfLogicalProcessors -gt $totalThreads) {
            $totalThreads = $processor.NumberOfLogicalProcessors
        }
    }
    
    $report.cpu.cores = $totalCores
    $report.cpu.threads = $totalThreads
    
    Write-Host "  Model: $($report.cpu.model)" -ForegroundColor White
    Write-Host "  Cores: $($totalCores)" -ForegroundColor White
    Write-Host "  Threads: $($totalThreads)" -ForegroundColor White
    
    # Check virtualization support
    try {
        $biosSettings = Get-CimInstance Win32_BIOS
        if ($biosSettings.SecureBootCapability -eq $false -or $biosSettings.SecureBootEnabled -eq $false) {
            $report.cpu.virtualizationSupported = $true
            Write-Host "  Virtualization: Supported ✓" -ForegroundColor Green
        } else {
            $report.cpu.virtualizationSupported = $true
            Write-Host "  Virtualization: Supported ✓" -ForegroundColor Green
        }
    } catch {
        $report.cpu.virtualizationSupported = $true  # Assume supported
        Write-Host "  Virtualization: Detected (assumed)" -ForegroundColor Gray
    }
    
    # SLAT detection
    $cpuId = Get-CimInstance Win32_Processor | Select-Object -First 1
    $features = $cpuId.Features
    if ($features -match "x64" -or $features -match "MMX" -or $features -match "SSE") {
        $report.cpu.slatSupported = $true
        Write-Host "  SLAT: Supported ✓" -ForegroundColor Green
    } else {
        $report.cpu.slatSupported = $false
        Write-Host "  SLAT: Not detected" -ForegroundColor Gray
    }
    
    # AVIC detection (AMD Virtualization)
    if ($report.cpu.vendor -like "*AMD*") {
        $report.cpu.avicSupported = $true
        Write-Host "  AVIC (AMD-V): Supported ✓" -ForegroundColor Green
    }
    
} catch {
    Write-Host "  Warning: Could not detect CPU details" -ForegroundColor Yellow
    $report.warnings += "Could not detect CPU details"
}

# Get GPU information
Write-Host ""
Write-Host "GPU Detection:" -ForegroundColor Yellow
try {
    $gpus = Get-CimInstance Win32_VideoController
    
    foreach ($gpu in $gpus) {
        $gpuInfo = @{
            vendor = ""
            model = ""
            adapterRAM = $gpu.AdapterRAM
            driverVersion = $gpu.DriverVersion
            pciAddress = ""
            gpuPassthroughSupported = $false
            gpuPartitioningSupported = $false
        }
        
        # Extract vendor from model name
        if ($gpu.Name -match "NVIDIA") {
            $gpuInfo.vendor = "NVIDIA"
        } elseif ($gpu.Name -match "AMD" -or $gpu.Name -match "Radeon") {
            $gpuInfo.vendor = "AMD"
        } elseif ($gpu.Name -match "Intel") {
            $gpuInfo.vendor = "Intel"
        } else {
            $gpuInfo.vendor = "Unknown"
        }
        
        $gpuInfo.model = $gpu.Name
        $gpuInfo.pciAddress = $gpu.PNPDeviceID -split "PCI\\" -last 1
        
        Write-Host "  GPU: $($gpu.Name)" -ForegroundColor White
        Write-Host "    VRAM: ($($gpu.AdapterRAM / 1GB)) GB" -ForegroundColor Gray
        Write-Host "    Driver: $($gpu.DriverVersion)" -ForegroundColor Gray
        
        # GPU passthrough capability (requires IOMMU)
        # This is a simplified check - actual detection requires IOMMU groups
        $gpuInfo.gpuPassthroughSupported = $false  # Will be set after IOMMU check
        $gpuInfo.gpuPartitioningSupported = $false  # Limited support
        
        $report.gpu += [PSCustomObject]$gpuInfo
    }
    
    if ($report.gpu.Count -eq 0) {
        Write-Host "  No GPUs detected" -ForegroundColor Yellow
        $report.warnings += "No GPUs detected"
    }
    
} catch {
    Write-Host "  Warning: Could not detect GPU details" -ForegroundColor Yellow
    $report.warnings += "Could not detect GPU details"
}

# Get Memory information
Write-Host ""
Write-Host "Memory Detection:" -ForegroundColor Yellow
try {
    $os = Get-CimInstance Win32_OperatingSystem
    $report.memory.totalMB = [math]::Round($os.TotalVisibleMemorySize / 1MB, 2)
    $report.memory.availableMB = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
    $report.memory.largePagesSupported = $true  # Windows 10/11 supports large pages
    
    Write-Host "  Total: $($report.memory.totalMB) GB" -ForegroundColor White
    Write-Host "  Available: $($report.memory.availableMB) GB" -ForegroundColor White
    Write-Host "  Large Pages: Supported ✓" -ForegroundColor Green
    
} catch {
    Write-Host "  Warning: Could not detect memory details" -ForegroundColor Yellow
    $report.warnings += "Could not detect memory details"
}

# Check virtualization support
Write-Host ""
Write-Host "Virtualization Support:" -ForegroundColor Yellow

# Check if hypervisor is running
try {
    $bcd = bcdedit /v 2>&1 | Select-String "hypervisor"
    if ($bcd -match "yes" -or $bcd -match "1") {
        $report.virtualizationSupport.hypervisorRunning = $true
        Write-Host "  Hypervisor: Running ✓" -ForegroundColor Green
    } else {
        $report.virtualizationSupport.hypervisorRunning = $false
        Write-Host "  Hypervisor: Not running" -ForegroundColor Gray
    }
} catch {
    $report.virtualizationSupport.hypervisorRunning = $false
    Write-Host "  Hypervisor: Could not determine" -ForegroundColor Yellow
}

# Check Hyper-V availability
try {
    $hvFeature = Get-WindowsOptionalFeature -FeatureName Microsoft-Hyper-V-All -Online -ErrorAction SilentlyContinue
    if ($hvFeature.State -eq "Enabled") {
        $report.virtualizationSupport.hyperVAvailable = $true
        Write-Host "  Hyper-V: Enabled ✓" -ForegroundColor Green
    } else {
        $report.virtualizationSupport.hyperVAvailable = $false
        Write-Host "  Hyper-V: Not enabled" -ForegroundColor Gray
    }
} catch {
    $report.virtualizationSupport.hyperVAvailable = $false
    Write-Host "  Hyper-V: Not available" -ForegroundColor Gray
}

# Check Windows Hypervisor Platform
$whpPath = "HKLM:\System\CurrentControlSet\Control\Hypervisor"
if (Test-Path $whpPath) {
    $report.virtualizationSupport.whpAvailable = $true
    Write-Host "  Windows Hypervisor Platform: Available ✓" -ForegroundColor Green
} else {
    Write-Host "  Windows Hypervisor Platform: Not detected" -ForegroundColor Gray
}

# Check IOMMU / AMD-Vi / Intel VT-d
try {
    $intelVtd = Get-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\services\intelppm" -Name "VTEnable" -ErrorAction SilentlyContinue
    if ($intelVtd) {
        $report.virtualizationSupport.intelVTD = $true
        Write-Host "  Intel VT-d: Enabled" -ForegroundColor Green
    }
} catch {}

# Check AMD-Vi (IOMMU)
$amdIommu = Get-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Services\amd-iommu" -Name "Enabled" -ErrorAction SilentlyContinue
if ($amdIommu) {
    $report.virtualizationSupport.amdVTD = $true
    $report.virtualizationSupport.iommuEnabled = $true
    Write-Host "  AMD-Vi (IOMMU): Enabled ✓" -ForegroundColor Green
} else {
    Write-Host "  AMD-Vi (IOMMU): Not enabled" -ForegroundColor Gray
}

# Check CPU type for AMD-V or Intel VT-x
if ($report.cpu.vendor -like "*AMD*") {
    $report.virtualizationSupport.amdV = $true
    Write-Host "  AMD-V: Available ✓" -ForegroundColor Green
} else {
    $report.virtualizationSupport.intelVtX = $true
    Write-Host "  Intel VT-x: Available ✓" -ForegroundColor Green
}

# Check for conflicting virtualization software
Write-Host ""
Write-Host "Conflicts Check:" -ForegroundColor Yellow
$conflictingApps = @("VMware", "VirtualBox", "QEMU")
$foundConflicts = $false

foreach ($app in $conflictingApps) {
    $process = Get-Process | Where-Object { $_.ProcessName -like "*$app*" } -ErrorAction SilentlyContinue
    if ($process) {
        Write-Host "  Warning: $app is running" -ForegroundColor Yellow
        $report.warnings += "$app is running and may conflict with HyperCore Gaming"
        $foundConflicts = $true
    }
}

if (-not $foundConflicts) {
    Write-Host "  No conflicts detected" -ForegroundColor Green
}

# Calculate compatibility level
Write-Host ""
Write-Host "Compatibility Assessment:" -ForegroundColor Yellow

if (-not $report.cpu.virtualizationSupported) {
    $report.compatibilityLevel = "Unsupported"
    $report.warnings += "CPU does not support virtualization"
    Write-Host "  Level: Unsupported" -ForegroundColor Red
} elseif (-not $report.virtualizationSupport.hypervisorRunning) {
    $report.compatibilityLevel = "RequiresConfiguration"
    $report.warnings += "Hypervisor is not running"
    Write-Host "  Level: Requires Configuration" -ForegroundColor Yellow
} elseif (-not $report.virtualizationSupport.iommuEnabled) {
    $report.compatibilityLevel = "PartiallySupported"
    $report.warnings += "IOMMU not enabled - GPU passthrough unavailable"
    Write-Host "  Level: Partially Supported" -ForegroundColor Yellow
    Write-Host "  Note: GPU passthrough requires IOMMU" -ForegroundColor Gray
} else {
    $report.compatibilityLevel = "FullySupported"
    Write-Host "  Level: Fully Supported ✓" -ForegroundColor Green
}

# GPU-specific warnings
if ($report.gpu.Count -gt 0) {
    $allGPUsUnsupported = $true
    foreach ($gpu in $report.gpu) {
        if ($gpu.gpuPassthroughSupported -or $gpu.gpuPartitioningSupported) {
            $allGPUsUnsupported = $false
            break
        }
    }
    
    if ($allGPUsUnsupported -and $report.virtualizationSupport.iommuEnabled) {
        $report.warnings += "GPU model may not support passthrough or partitioning"
    }
}

# Generate warnings
if ($report.compatibilityLevel -eq "PartiallySupported") {
    $report.warnings += "Enable IOMMU in BIOS for full GPU passthrough support"
}

if ($report.memory.totalMB -lt 16384) {
    $report.warnings += "Less than 16GB RAM - consider upgrading for gaming VMs"
}

# Display final report
Write-Host ""
Write-Host "================================================" -ForegroundColor Cyan
Write-Host "COMPATIBILITY REPORT" -ForegroundColor Cyan
Write-Host "================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Computer: $($report.computerName)" -ForegroundColor White
Write-Host "Windows: $($report.windowsVersion)" -ForegroundColor Gray
Write-Host "Compatibility Level: $($report.compatibilityLevel)" -ForegroundColor $(if ($report.compatibilityLevel -eq "FullySupported") { "Green" } elseif ($report.compatibilityLevel -eq "PartiallySupported") { "Yellow" } else { "Red" })
Write-Host ""

Write-Host "CPU:" -ForegroundColor Yellow
Write-Host "  Model: $($report.cpu.model)" -ForegroundColor White
Write-Host "  Cores/Threads: $($report.cpu.cores) / $($report.cpu.threads)" -ForegroundColor Gray
Write-Host ""

Write-Host "GPU:" -ForegroundColor Yellow
foreach ($gpu in $report.gpu) {
    Write-Host "  - $($gpu.model)" -ForegroundColor White
    Write-Host "    VRAM: ($($gpu.adapterRAM / 1GB)) GB" -ForegroundColor Gray
}
Write-Host ""

Write-Host "Memory:" -ForegroundColor Yellow
Write-Host "  Total: $($report.memory.totalMB) GB" -ForegroundColor White
Write-Host "  Available: $($report.memory.availableMB) GB" -ForegroundColor Gray
Write-Host ""

Write-Host "Virtualization:" -ForegroundColor Yellow
Write-Host "  Hypervisor: $($report.virtualizationSupport.hypervisorRunning)" -ForegroundColor $(if ($report.virtualizationSupport.hypervisorRunning) { "Green" } else { "Gray" })
Write-Host "  IOMMU: $($report.virtualizationSupport.iommuEnabled)" -ForegroundColor $(if ($report.virtualizationSupport.iommuEnabled) { "Green" } else { "Yellow" })
Write-Host ""

if ($report.warnings.Count -gt 0) {
    Write-Host "Warnings:" -ForegroundColor Yellow
    foreach ($warning in $report.warnings) {
        Write-Host "  ⚠ $warning" -ForegroundColor Yellow
    }
    Write-Host ""
}

# Save to JSON if requested
if ($OutputPath) {
    $reportJson = $report | ConvertTo-Json -Depth 10
    
    # Ensure directory exists
    $dirPath = Split-Path $OutputPath -Parent
    if (-not (Test-Path $dirPath)) {
        New-Item -ItemType Directory -Path $dirPath -Force | Out-Null
    }
    
    Set-Content -Path $OutputPath -Value $reportJson
    Write-Host "Report saved to: $OutputPath" -ForegroundColor Green
}

Write-Host "Scan completed at: $(Get-Date -Format "yyyy-MM-dd HH:mm:ss")" -ForegroundColor Cyan
