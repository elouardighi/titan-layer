## TITAN LAYER — measured Qwen4 speeds (RX 7800 XT 16 GB)

Promoted default (246 measured runs, full tables in **[REPRODUCE.md](REPRODUCE.md)**):

```text
llama-server -c 102400 -ctk q4_0 -ctv q4_0 -fa on -np 1 -ncmoe 22 -ngl 99
  --spec-type draft-mtp --spec-draft-n-max 3 --backend-sampling
  -b 2048 -ub 512 -t 8 --threads-batch 8 --lazy-mode on --cache-ram 0
  -ot ".*per_layer_token_embd.*=CPU"
```

Measured (N=3 medians, warm): **pp 294 tok/s · tg 60–70 tok/s · VRAM 13.83 GiB**.
Max-prefill variant (`-ub 1024`): **pp 492 tok/s**. Max context 256k: pp 229 / tg 29.
(Reproduce every number: `REPRODUCE.md`; raw rows in `data/bench/**/*.jsonl`.)

---

# HyperCore Gaming - Advanced Windows Virtualization Platform

A production-grade virtualization application designed for running Windows VMs with GPU passthrough and gaming optimization.

## System Requirements

### Host System
- **OS:** Windows 10/11 Pro or Enterprise (64-bit)
- **CPU:** AMD Ryzen 7000+ series or Intel 12th Gen+ with virtualization support
- **RAM:** 16GB minimum (32GB recommended)
- **GPU:** AMD RX 5000+ or NVIDIA GTX 1000+ series
- **Storage:** 100GB free space for VM images
- **Virtualization:** AMD-V / Intel VT-x enabled in BIOS

### Target VM
- Windows 10/11 (64-bit)
- Minimum 4GB RAM, 2 CPU cores, 50GB storage
- Dedicated GPU recommended for gaming

## Architecture

```
HyperCore Gaming
├── Desktop Application (Electron + TypeScript)
├── Native Service (Rust)
│   ├── Virtualization Engine
│   │   ├── Windows Hypervisor Platform (WHP)
│   │   ├── Hyper-V Integration
│   │   └── Device Assignment Manager
│   ├── Hardware Scanner
│   ├── GPU Partitioning Manager
│   └── VM Lifecycle Controller
└── VM Backend
    ├── Virtual Hardware Emulation
    ├── GPU Passthrough
    ├── USB Controller
    └── Network Virtualization
```

## Virtualization Technologies

### Primary: Windows Hypervisor Platform (WHP)
- Works on Windows 10/11 without full Hyper-V
- Lower overhead than full Hyper-V
- Direct access to hardware virtualization extensions
- Suitable for GPU passthrough scenarios

### Secondary: Hyper-V Integration
- Full Hyper-V deployment when available
- Advanced features: GPU-P, DDA
- Better device isolation

### Fallback: QEMU/KVM
- Alternative backend for specific use cases
- VirtIO device support

## Hardware Support Matrix

| Component | Supported | Notes |
|-----------|-----------|-------|
| AMD Ryzen 7000+ | ✅ Full | AVIC, SEV support |
| Intel 12th+ | ✅ Full | VT-x, VT-d support |
| AMD RX 5000+ | ⚠️ Limited | GPU-P support varies |
| NVIDIA GTX 1000+ | ⚠️ Limited | Depends on Windows version |
| Intel Arc | ❌ Not Tested | Research in progress |

## GPU Passthrough Modes

### Mode A: GPU Partitioning (GPU-P)
- Shares GPU between host and guest
- Requires Windows 11 + specific drivers
- Limited to 4GB VRAM per partition
- Best for productivity workloads

### Mode B: Dedicated Assignment (DDA)
- Exclusive GPU access to VM
- Requires IOMMU support
- Host cannot use GPU while VM is running
- Best for gaming

### Mode C: Virtual Acceleration
- Paravirtualized graphics
- VirtIO GPU with 3D acceleration
- No hardware passthrough
- Fallback option

## Installation

```bash
# Clone repository
git clone https://github.com/hypercore/hypercore-gaming.git
cd hypercore-gaming

# Install dependencies
npm install

# Run in development mode
npm run dev

# Build for production
npm run build:win
```

## Quick Start

### 1. Hardware Compatibility Scan
Run the compatibility scanner to check:
- CPU virtualization support
- GPU passthrough capabilities
- IOMMU group configuration
- Memory allocation

### 2. Create First VM
Use the VM wizard:
1. Select VM name
2. Choose Windows ISO
3. Allocate resources (CPU, RAM, GPU)
4. Configure storage
5. Start installation

### 3. Gaming Configuration
Optimize for gaming:
- Pin VM CPU cores to host cores
- Assign dedicated GPU
- Enable large-page support
- Configure high refresh rate

## Troubleshooting

### GPU Passthrough Not Working
1. Verify IOMMU is enabled in BIOS
2. Check GPU is in separate IOMMU group
3. Ensure no host drivers are using the GPU
4. Try different passthrough mode

### VM Won't Start
1. Check Windows Hypervisor Platform is enabled
2. Verify no conflicting virtualization software
3. Ensure sufficient RAM and storage
4. Check event logs for errors

### Poor Performance
1. Enable CPU core pinning
2. Use fixed-size disks instead of dynamic
3. Allocate sufficient RAM (minimum 4GB)
4. Use NVMe storage if available

## Security

- Privileged service runs with minimal permissions
- VM isolation from host
- Signed driver installations required
- Encrypted VM disk images (optional)
- Audit logging for all operations

## Contributing

See CONTRIBUTING.md for development guidelines.

## License

MIT License - See LICENSE file for details.
