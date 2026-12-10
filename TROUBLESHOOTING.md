# HyperCore Gaming - Troubleshooting Guide

## Common Issues and Solutions

### Issue: Application Won't Start

**Symptoms:**
- Double-clicking the app does nothing
- Error dialog appears on startup

**Solutions:**

1. **Run as Administrator**
   - Right-click the application
   - Select "Run as administrator"

2. **Check Visual C++ Redistributables**
   - Download and install Visual C++ 2019+ redistributables
   - Microsoft website: https://aka.ms/vs/17/release/vc_redist.x64.exe

3. **Check Event Viewer**
   - Press Win + R, type `eventvwr.msc`
   - Look for errors under "Windows Logs > Application"

### Issue: Service Not Running

**Symptoms:**
- "Service not running" error message
- Features not available

**Solutions:**

1. **Start the service manually**
   ```powershell
   Start-Service -Name "HyperCoreService"
   ```

2. **Check service status**
   ```powershell
   Get-Service -Name "HyperCoreService"
   ```

3. **Review service logs**
   - Located in: `%APPDATA%\HyperCore Gaming\logs\`
   - Check `service.log` for errors

4. **Restart the service**
   ```powershell
   Restart-Service -Name "HyperCoreService"
   ```

### Issue: Hardware Scan Fails

**Symptoms:**
- Scan hangs or times out
- Incomplete or missing information

**Solutions:**

1. **Run PowerShell as Administrator**
   ```powershell
   .\hardware-scan.ps1
   ```

2. **Check for conflicting software**
   - Close VMware, VirtualBox, QEMU
   - Disable WSL2 if not needed
   - Temporarily disable antivirus

3. **Update Windows**
   - Install latest Windows updates
   - Ensure you're on Windows 10/11 Pro

4. **Check BIOS settings**
   - Verify virtualization is enabled
   - Enable IOMMU/VT-d if available

### Issue: GPU Passthrough Not Working

**Symptoms:**
- GPU passthrough option disabled
- "GPU passthrough not supported" warning
- VM runs with poor graphics performance

**Solutions:**

1. **Verify IOMMU is enabled**
   ```powershell
   # Check IOMMU groups
   Get-PnpDevice | Where-Object {$_.Status -eq "OK"} | Select-Object DeviceID, Name, Status
   ```

2. **Check GPU in IOMMU group**
   - Use hardware-scan.ps1 to view IOMMU groups
   - GPU should be in separate group from CPU

3. **Disable host GPU drivers**
   - In Device Manager, disable the GPU before starting VM
   - Use DDA (Discrete Device Assignment)

4. **Try different passthrough modes**
   - Virtual Acceleration (fallback)
   - GPU Partitioning (if supported)
   - Dedicated Assignment (full passthrough)

5. **Check Windows version**
   - GPU-P requires Windows 11 22H2+
   - Some GPUs not supported on older versions

### Issue: VM Won't Start

**Symptoms:**
- Start button doesn't work
- "Failed to start VM" error
- VM immediately stops

**Solutions:**

1. **Check resource allocation**
   - Ensure sufficient RAM available
   - Don't over-allocate CPU cores
   - Verify disk space

2. **Review VM configuration**
   ```powershell
   Get-Content "$env:APPDATA\HyperCore Gaming\vms\<VM_ID>\config.json" | ConvertFrom-Json
   ```

3. **Check hypervisor status**
   ```powershell
   bcdedit /v | findstr hypervisor
   ```

4. **Look at event logs**
   - Event Viewer > Applications and Services Logs > HyperCore
   - Check for specific error codes

5. **Verify ISO image**
   - Check ISO is not corrupted
   - Ensure Windows 10/11 ISO is valid

### Issue: Poor VM Performance

**Symptoms:**
- VM is slow
- Low frame rates in games
- High latency

**Solutions:**

1. **Enable CPU core pinning**
   - Pin VM CPU cores to specific host cores
   - Avoid hyperthreading for gaming

2. **Use fixed-size disk**
   - Dynamic disks have performance overhead
   - Use SSD/NVMe storage

3. **Allocate sufficient resources**
   - Minimum 4 CPU cores for gaming
   - At least 8GB RAM
   - Dedicated GPU if available

4. **Enable large-page support**
   ```powershell
   # Enable in Windows
   bcdedit /set hypervisorsettings hypervisorlargepages on
   ```

5. **Use virtIO drivers**
   - Install virtIO network drivers
   - Install virtIO block storage drivers
   - Use paravirtualized devices

### Issue: Network Not Working in VM

**Symptoms:**
- No internet in VM
- Can't connect to network

**Solutions:**

1. **Check network mode**
   - NAT mode for internet access
   - Bridged mode for local network

2. **Verify network adapter**
   - Check host network adapter is available
   - Ensure no IP conflicts

3. **Configure firewall**
   - Allow HyperCore through Windows Firewall
   - Check antivirus firewall settings

4. **Check VM network settings**
   - Verify MAC address is unique
   - Ensure DHCP is enabled

### Issue: Audio Not Working

**Symptoms:**
- No sound in VM
- Audio crackling or skipping

**Solutions:**

1. **Select audio device**
   - In VM settings, select audio device
   - Choose "Auto" for default

2. **Check audio format**
   - Use 16-bit/44.1kHz for compatibility
   - Avoid high sample rates for gaming

3. **Install audio drivers**
   - Use virtIO audio drivers
   - Install guest additions

4. **Check host audio**
   - Ensure host isn't using exclusive mode
   - Close other audio applications

### Issue: USB Passthrough Fails

**Symptoms:**
- USB device not detected in VM
- "Device busy" error

**Solutions:**

1. **Unbind from host**
   - In Device Manager, disable USB device
   - Wait a moment before starting VM

2. **Check USB controller**
   - Ensure USB 3.0 controller is available
   - Use dedicated USB controller for gaming

3. **Select USB mode**
   - USB 3.0 passthrough for speed
   - USB 2.0 for compatibility

4. **Reconnect device**
   - Unplug and replug USB device
   - Try different USB port

### Issue: VM Crashes

**Symptoms:**
- VM stops unexpectedly
- "VM crashed" message
- Blue screen in VM

**Solutions:**

1. **Check resource limits**
   - Ensure host has enough memory
   - Don't over-allocate CPU

2. **Review crash dump**
   - Check `%APPDATA%\HyperCore Gaming\crash_dumps\`
   - Analyze dump files

3. **Update drivers**
   - Update GPU drivers on host
   - Update VM guest additions

4. **Disable aggressive features**
   - Disable GPU partitioning
   - Use virtual graphics acceleration

5. **Increase memory**
   - Add more physical RAM
   - Reduce VM memory allocation

## Advanced Troubleshooting

### Enable Debug Logging

```powershell
# Set log level to debug
$env:HYPERCORE_LOG_LEVEL = "debug"

# Restart the service
Restart-Service -Name "HyperCoreService"
```

### Manual Service Restart

```powershell
# Stop service
net stop HyperCoreService

# Start service
net start HyperCoreService

# View service logs
Get-Content "$env:APPDATA\HyperCore Gaming\logs\service.log" -Tail 100
```

### Reset Configuration

```powershell
# Backup current config
Copy-Item "$env:APPDATA\HyperCore Gaming" -Destination "C:\hypercore-backup" -Recurse

# Reset configuration
Remove-Item "$env:APPDATA\HyperCore Gaming\config.json"

# Restart application
```

### Clean Reinstall

1. Uninstall HyperCore Gaming
2. Delete `%APPDATA%\HyperCore Gaming`
3. Delete `C:\Program Files\HyperCore Gaming`
4. Reboot system
5. Reinstall from installer

## Getting Help

If you're still experiencing issues:

1. **Collect diagnostics**
   ```powershell
   .\hardware-scan.ps1 -OutputPath "C:\diagnostics\compatibility.json"
   ```

2. **Gather logs**
   - Service logs: `%APPDATA%\HyperCore Gaming\logs\`
   - Application logs: `%APPDATA%\HyperCore Gaming\logs\app.log`
   - Event Viewer logs

3. **Create a support ticket**
   - Visit GitHub Issues page
   - Include compatibility report
   - Attach relevant logs
   - Describe the issue in detail

4. **Check known issues**
   - Review GitHub Issues for similar problems
   - Check release notes for known limitations

## Performance Optimization Tips

- Use NVMe storage for VM disks
- Pin VM CPU to specific cores
- Allocate RAM statically
- Use virtIO drivers
- Enable large-page support
- Disable host GPU while VM is running
- Use dedicated USB controller for gaming peripherals

## Security Notes

- Never run VMs with admin privileges unless necessary
- Keep host and VM isolated on network
- Use strong passwords for VMs
- Regularly update VM guest additions
- Backup VM configurations regularly
