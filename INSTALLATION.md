# HyperCore Gaming - Installation Guide

## Prerequisites

Before installing HyperCore Gaming, ensure your system meets these requirements:

### Hardware Requirements

- **CPU**: AMD Ryzen 7000+ series or Intel 12th Gen+ with virtualization support
- **RAM**: 16GB minimum (32GB recommended for gaming VMs)
- **GPU**: AMD RX 5000+ or NVIDIA GTX 1000+ series
- **Storage**: 100GB free space for VM images
- **Motherboard**: Supports IOMMU/AMD-Vi/Intel VT-d

### Software Requirements

- **OS**: Windows 10/11 Pro or Enterprise (64-bit)
- **BIOS**: Virtualization (AMD-V/VT-x) enabled
- **Hypervisor**: Windows Hypervisor Platform or Hyper-V

## Installation Steps

### Step 1: Download the Installer

Download the latest installer from the releases page:
```
hypercore-gaming-1.0.0.exe
```

### Step 2: Run the Installer

1. Double-click the installer
2. Choose installation directory (default: C:\Program Files\HyperCore Gaming)
3. Select desktop and start menu shortcuts
4. Click "Install"

### Step 3: Install Device Drivers (if needed)

If GPU passthrough is enabled, you may need to install:

1. **VirtIO drivers** (for paravirtualized devices)
2. **Guest additions** (for improved graphics/audio)

These are typically included in the VM ISO images.

### Step 4: First Run

1. Launch HyperCore Gaming from the desktop shortcut
2. Run the Hardware Compatibility Scan
3. Review the compatibility report
4. Create your first VM

## Post-Installation Configuration

### Enable IOMMU (for GPU Passthrough)

#### For AMD Systems

1. Restart your computer and enter BIOS/UEFI
2. Enable "IOMMU" or "AMD-Vi"
3. Save and exit

#### For Intel Systems

1. Restart your computer and enter BIOS/UEFI
2. Enable "VT-d" or "Intel Virtualization Technology for Directed I/O"
3. Save and exit

### Enable Windows Features

Open PowerShell as Administrator and run:

```powershell
# Enable Windows Hypervisor Platform
dism.exe /online /Enable-Feature /FeatureName:Microsoft-Hypervisor-Platform /All

# Enable Hyper-V (optional, requires reboot)
dism.exe /online /Enable-Feature /FeatureName:Microsoft-Hyper-V-All /All

# Reboot required after Hyper-V enablement
Restart-Computer
```

### Configure Firewall

Add an exception for HyperCore Gaming:

```powershell
New-NetFirewallRule -DisplayName "HyperCore Gaming" -Direction Inbound -Action Allow -Program "C:\Program Files\HyperCore Gaming\hypercore-service.exe" -Enabled True
```

## Troubleshooting

### "Service failed to start"

1. Check Windows Event Viewer for errors
2. Ensure no conflicting virtualization software is running
3. Verify antivirus isn't blocking the service
4. Run as Administrator

### "GPU passthrough not available"

1. Verify IOMMU is enabled in BIOS
2. Check that GPU is in separate IOMMU group
3. Ensure host doesn't use the GPU while VM is running
4. Try different passthrough mode

### "Hypervisor not running"

1. Enable Windows Hypervisor Platform
2. Disable conflicting hypervisors (VMware, VirtualBox)
3. Check BIOS virtualization settings
4. Run `bcdedit /enum {current}` to verify

### "Not enough memory"

1. Close unnecessary applications
2. Reduce VM RAM allocation
3. Add more physical RAM
4. Enable large-page support

## Uninstallation

1. Open Windows Settings > Apps
2. Find "HyperCore Gaming"
3. Click "Uninstall"
4. Follow the wizard

To remove all data:
```powershell
Remove-Item -Recurse -Force "$env:APPDATA\HyperCore Gaming"
```

## Updating

1. Download the latest installer
2. Run the installer (keeps existing VMs)
3. Restart if prompted

## Support

For issues and questions:

- Check the [Troubleshooting Guide](TROUBLESHOOTING.md)
- Visit the [GitHub Issues](https://github.com/hypercore/hypercore-gaming/issues) page
- Contact support: support@hypercore.com
