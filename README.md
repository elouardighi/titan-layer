![TITAN LAYER hero — 494 pp/s · 61.9 tg/s · 102,400 ctx · 13.83 GiB VRAM](docs/assets/hero-main.svg)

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

### Every profile, measured (N=3 medians unless noted)

| profile | ctx / KV / ncmoe / MTP / ub / bs | pp tok/s | tg tok/s | proc VRAM | when to use it |
|---|---|---|---|---|---|
| **★ Promoted default** | 102400 · q4_0 · 22 · d3 ungated · 512 · **-bs** | 294.3 | **61.9 mean** (json 68.6/69.9) | 13.83 GiB | everyday chat/coding at 100k |
| Max prefill | 102400 · q4_0 · 22 · d3 · **1024** · -bs | **494.4** | 55.6 (json 65.5/68.8) | 14.17 GiB | ingesting huge documents fast |
| Max prefill, VRAM-trimmed | 102400 · q4_0 · 23 · d3 · 1024 · -bs | 464.7 | prose weak (acc 48%) | 13.71 GiB | pp speed with tighter VRAM |
| BASE (pre-`-bs`) | 102400 · q4_0 · 22 · d3 · 512 · — | 298.1 | 52.3 mean | 13.83 GiB | reference point |
| MTP off | 102400 · q4_0 · 22 · off · 512 · — | 289.2 (warm50) | ~33 | 14.02 GiB | pure prefill / needle checks |
| Gated MTP | 51200 · q4_0 · 22 · d3 p_min 0.70 | ~236 | ~50.8, acc **97–99%** | 14.52 GiB | acceptance quality > raw tg |
| Fastest decode | 32768 · q8_0 · 21 · d3 | 43.2 (cached) | **61.0**, acc 86% | 13.78 GiB | small-context maximum tg |
| Max context | 256000 · q4_0 · 26 · off | 229.1 | 28.9 | 14.16 GiB | longest stable context, needle 3/3 |
| d2 (rejected) | 102400 · q4_0 · 22 · d2/nmin1 | 289.6 | 50.5 | 13.82 GiB | never beat d3 here — don't use |
| tb16 threads (rejected) | any · `-t 8 -tb 16` | ≈290 | 55.2 mean (−10%) | 13.83 GiB | SMT contention hurts; keep tb8 |

### Why TITAN LAYER beats LM Studio for this model on this PC

Same `llama-server` engine underneath — the difference is **what TITAN does
around it**, all measured on this machine (RX 7800 XT, 16 GB RAM):

1. **Correct placement for Qwen4's 10.7 GiB per-layer table.** LM Studio's
   generic loader leaves `per_layer_token_embd` to default placement;
   TITAN pins it to CPU + `--lazy-mode on` so it never eats VRAM or RAM.
   Measured failure mode without this: server dies/thrashes at 102k.
2. **Tuned expert residency.** `-ncmoe 22` (22 of 41 MoE layers on CPU) is the
   measured sweet spot at 102k/q4_0 (13.83 GiB). A generic "offload all"
   spills past 14.5 GiB; "offload none" starves prefill.
3. **Full expert warming.** TITAN pages all 10.57 GiB of CPU experts into the
   OS cache after every load (~10–20 s). Measured: first-request pp
   139 → **289**, decode 27 → **58–69 tok/s**. LM Studio loads cold.
4. **MTP + backend sampling on.** Built-in draft-MTP (`d3`) + GPU sampling
   (`-bs`) = **+18% mean tg** over the same config without `-bs`
   (61.9 vs 52.3), acceptance 67–99% depending on workload.
5. **No RAM hoarding.** `--cache-ram 0` (default is 8 GiB!) plus orphan-process
   hygiene (an orphan alone collapsed pp 290 → 50). LM Studio does neither.
6. **Measured, not guessed.** 246 benchmark runs across 7 suites with median
   gates before anything became default — including rejected variants
   (d2, tb16, ub1024-at-ncmoe22) kept in the data so you can see *why*.

Honest limits: MTP acceptance is workload-dependent (free-form prose can drop
to ~40%, erasing the gain); `-ub 1024` prefill (494 pp) costs +0.34 GiB and
needs ncmoe23 to stay in budget; 256k+MTP is still unproven. LM Studio remains
nicer for one-click model browsing — TITAN wins on speed, context, and proof.

### Charts (measured, medians)

![Prefill speed by profile](docs/assets/pp-by-profile.svg)

![Decode speed by profile](docs/assets/tg-by-profile.svg)

![Prefill vs decode scaling with context](docs/assets/context-scaling.svg)

![Best decode by context](docs/assets/tg-by-context.svg)

![Cold vs warmed prefill](docs/assets/warm-vs-cold.svg)

![Process VRAM by profile](docs/assets/vram-by-profile.svg)

![MTP acceptance by workload](docs/assets/acceptance.svg)

![Draft depth d2 vs d3](docs/assets/draft-depth.svg)

![Threads tb8 vs tb16](docs/assets/threads-ab.svg)

![KV q8_0 vs q4_0](docs/assets/kv-compare.svg)

![Decode by residency warm level](docs/assets/residency-tg.svg)

![First-request cold penalty](docs/assets/cold-penalty.svg)

![Max-context prefill ladder](docs/assets/max-ctx-pp.svg)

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
