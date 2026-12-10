# HyperCore Gaming - Developer Guide

## Project Structure

```
hypercore-gaming/
├── electron/                    # Electron application
│   ├── src/
│   │   ├── main.ts             # Electron main process
│   │   ├── preload.ts          # Preload script (secure IPC)
│   │   └── renderer/
│   │       ├── index.tsx       # React entry point
│   │       ├── App.tsx         # Main React component
│   │       └── types.d.ts      # TypeScript declarations
│   ├── styles/
│   │   └── main.css            # Main stylesheet
│   ├── index.html              # Main HTML
│   └── package.json            # Dependencies
│
├── service/                     # Native backend service (Rust)
│   ├── src/
│   │   └── main.rs             # Service implementation
│   ├── Cargo.toml              # Rust dependencies
│   └── build.rs                # Build configuration
│
├── types.ts                     # Shared TypeScript types
├── package.json                 # Root package.json
├── tsconfig.json               # TypeScript configuration
│
├── hardware-scan.ps1           # Hardware compatibility scanner
├── README.md                   # Project overview
├── INSTALLATION.md             # Installation guide
├── TROUBLESHOOTING.md          # Troubleshooting guide
└── BUILD.md                    # Build instructions
```

## Development Setup

### Prerequisites

1. **Node.js** v18+ (https://nodejs.org)
2. **Rust** 1.75+ (https://rustup.rs)
3. **Visual Studio Build Tools** (for native modules)
4. **Git** (for version control)

### Installing Dependencies

```bash
# Install root dependencies
npm install

# Install Electron dependencies
cd electron
npm install

# Install Rust dependencies (in service directory)
cd service
cargo fetch
```

### Building the Project

```bash
# Build TypeScript (from root)
npm run build

# Or build TypeScript with watch mode
npm run watch

# Build native service
cd service
cargo build --release

# Copy service to electron directory
copy /Y target\release\hypercore-service.exe ..\electron\resources\app\service\
```

### Running in Development Mode

```bash
# From root directory
npm run dev
```

This runs:
- TypeScript compiler in watch mode
- Electron application
- Auto-reload on code changes

### Building for Production

```bash
# Build TypeScript
npm run build

# Build Windows installer
npm run build:win

# Output will be in dist/
```

## Architecture

### Service Architecture

The native service (Rust) handles:

1. **Hardware Detection**
   - CPU feature detection
   - GPU enumeration
   - Memory analysis
   - Virtualization capabilities

2. **VM Lifecycle Management**
   - VM creation
   - Start/stop/pause/resume
   - Snapshot management
   - State persistence

3. **Device Management**
   - GPU passthrough/assignment
   - USB device handling
   - Network interface configuration
   - Audio device routing

4. **Hypervisor Communication**
   - Windows Hypervisor Platform (WHP) API
   - Hyper-V management
   - Device I/O virtualization

### Electron Architecture

The desktop application (Electron + TypeScript) provides:

1. **User Interface**
   - Dashboard with hardware stats
   - VM creation wizard
   - Compatibility reports
   - Real-time monitoring

2. **IPC Communication**
   - Secure channel to native service
   - Event-driven updates
   - Command/response pattern

3. **State Management**
   - VM list management
   - Configuration persistence
   - Hardware reports

## Key Components

### Hardware Detection Module

**Location**: `service/src/hardware.rs`

**Responsibilities**:
- CPU feature detection (virtualization, SLAT, AVIC)
- GPU enumeration and capability detection
- Memory analysis
- Virtualization platform detection
- IOMMU group identification

**Key Functions**:
```rust
pub fn scan_cpu() -> CPUDetection;
pub fn scan_gpus() -> Vec<GPUDetection>;
pub fn scan_memory() -> MemoryDetection;
pub fn detect_virtualization_support() -> VirtualizationSupport;
```

### VM Manager Module

**Location**: `service/src/vm_manager.rs`

**Responsibilities**:
- VM configuration management
- Virtual disk creation
- VM state transitions
- Resource allocation

**Key Functions**:
```rust
pub fn create_vm(config: VMConfig) -> Result<String, Error>;
pub fn start_vm(vm_id: &str) -> Result<VMState, Error>;
pub fn stop_vm(vm_id: &str) -> Result<(), Error>;
pub fn get_vm_config(vm_id: &str) -> Result<VMConfig, Error>;
```

### GPU Passthrough Module

**Location**: `service/src/gpu_passthrough.rs`

**Responsibilities**:
- GPU partitioning (GPU-P)
- Discrete Device Assignment (DDA)
- VRAM reservation
- Device isolation

**Key Functions**:
```rust
pub fn prepare_gpu_for_passthrough(gpu: &GPUAssignment) -> Result<(), Error>;
pub fn release_gpu(gpu: &GPUAssignment) -> Result<(), Error>;
pub fn get_gpu_capability(pci_address: &str) -> Result<GPUCapability, Error>;
```

### Hypervisor Interface

**Location**: `service/src/hypervisor.rs`

**Responsibilities**:
- WHP API wrapper
- Hyper-V integration
- VM session management
- Device binding/unbinding

**Key Functions**:
```rust
pub fn initialize_hypervisor() -> Result<HypervisorSession, Error>;
pub fn start_vm_session(session: &mut HypervisorSession, vm: &VMConfig) -> Result<(), Error>;
pub fn pause_vm(session: &mut HypervisorSession, vm_id: &str) -> Result<(), Error>;
```

## Development Workflow

### Code Style

Follow these guidelines:

1. **Rust Service**
   - Use `rustfmt` for formatting
   - Run `cargo clippy` for linting
   - Follow Rust API guidelines

2. **TypeScript/Electron**
   - Use Prettier for formatting
   - Enable strict TypeScript mode
   - Follow React best practices

3. **Documentation**
   - Document all public APIs
   - Include examples where helpful
   - Keep README updated

### Testing

#### Unit Tests

```bash
# Rust tests
cd service
cargo test

# TypeScript tests
cd electron
npm test
```

#### Integration Tests

```bash
# Run integration test suite
npm run test:integration
```

#### Manual Testing

1. Start the service
2. Run hardware scan
3. Create a test VM
4. Test start/stop/pause
5. Verify GPU passthrough (if available)

### Git Workflow

```bash
# Create feature branch
git checkout -b feature/your-feature-name

# Make changes
# Commit frequently with clear messages
git commit -m "feat: add new feature"

# Push to remote
git push origin feature/your-feature-name

# Create pull request
# Request review
# Merge after approval
```

## Build Process Details

### Rust Service Build

The native service is compiled using:

```bash
cargo build --release

# Features enabled:
# - Windows Hypervisor Platform API
# - WMI/CIM queries
# - Device management APIs
# - Logging and error handling
```

### Electron Build

Electron is built using:

```bash
# Compile TypeScript
tsc

# Bundle resources
electron-builder --win

# Output formats:
# - NSIS installer (.exe)
# - Portable directory
```

### Code Signing (Production)

For production builds, sign the executable:

```bash
electron-builder --win \
  --signing-cert path\to\certificate.pfx \
  --signing-cert-password password \
  --publish always
```

## API Documentation

### Service API (Internal)

The native service communicates via:

1. **Standard Input/Output**
   - JSON messages over stdin/stdout
   - Command/response pattern
   - Example:
     ```json
     {"command": "scan_hardware"}
     {"type": "hardware_report", "data": {...}}
     ```

2. **Local IPC (Future)**
   - Named pipes for production
   - Secure socket communication
   - Authentication layer

### IPC API (Renderer to Main)

The preload script exposes:

```typescript
interface ElectronAPI {
  getHardwareReport(): Promise<HardwareReport>;
  createVM(config: VMConfig): Promise<Result>;
  startVM(vmId: string): Promise<Result>;
  stopVM(vmId: string): Promise<Result>;
  pauseVM(vmId: string): Promise<Result>;
  getVMList(): Promise<VMListItem[]>;
  // ...
}
```

## Debugging

### Service Debugging

```bash
# Run service with debug output
cd service
RUST_LOG=debug cargo run --release

# Attach debugger
cargo build --release
# Then attach Visual Studio or VS Code
```

### Electron Debugging

```bash
# Enable dev tools
npm run dev

# Open DevTools
# Press F12 in the application
```

### Log Files

Logs are stored in:
```
%APPDATA%\HyperCore Gaming\logs\
├── service.log
├── app.log
└── error.log
```

### Common Debug Patterns

1. **Enable verbose logging**
   ```rust
   log::set_max_level(log::LevelFilter::Debug);
   ```

2. **Dump VM state**
   ```rust
   eprintln!("VM State: {:#?}", vm_state);
   ```

3. **Profile performance**
   ```rust
   use std::time::Instant;
   let start = Instant::now();
   // ... code ...
   println!("Took: {:?}", start.elapsed());
   ```

## Performance Considerations

### Memory Management

- Use `Arc<Mutex<>>` for shared state
- Avoid excessive cloning
- Use `Cow` for string operations
- Implement proper cleanup

### CPU Optimization

- Pin performance-critical code to specific cores
- Use lock-free data structures where possible
- Batch operations to reduce context switches

### I/O Optimization

- Use async I/O for network operations
- Buffer writes to disk
- Implement caching for frequent queries

## Security Best Practices

### Principle of Least Privilege

- Service runs with minimal required privileges
- UI has no direct hardware access
- All privileged operations go through service

### Input Validation

- Validate all user input
- Sanitize file paths
- Check buffer sizes
- Prevent injection attacks

### Secure Communication

- Use encrypted channels (future)
- Validate message format
- Implement rate limiting
- Log all privileged operations

### Error Handling

- Never expose internal errors to users
- Log errors securely
- Provide user-friendly error messages
- Don't crash on recoverable errors

## Contributing

### How to Contribute

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Write tests
5. Submit a pull request

### Code Review Guidelines

- Follow coding standards
- Include tests for new features
- Update documentation
- Ensure proper error handling

### Issue Labels

- `bug`: Something isn't working
- `enhancement`: New feature request
- `documentation`: Documentation improvements
- `good first issue`: Good for newcomers
- `help wanted`: Extra attention needed

## Release Process

1. Update version in `package.json` and `Cargo.toml`
2. Update changelog
3. Run full test suite
4. Build for production
5. Sign executables
6. Create GitHub release
7. Publish installer

## Future Roadmap

### Phase 1: Core Features
- [x] Basic VM creation
- [x] Hardware detection
- [x] GPU passthrough framework
- [ ] Complete GPU assignment
- [ ] USB passthrough

### Phase 2: Performance
- [ ] CPU core pinning
- [ ] NUMA awareness
- [ ] Large-page memory
- [ ] Optimized I/O

### Phase 3: Advanced Features
- [ ] Live migration
- [ ] Snapshot management
- [ ] Backup/restore
- [ ] Multi-VM orchestration

### Phase 4: Polish
- [ ] Enhanced monitoring
- [ ] Performance profiling
- [ ] User feedback system
- [ ] Comprehensive documentation

## Resources

### Official Documentation

- [Windows Hypervisor Platform](https://docs.microsoft.com/windows/win32/hypervisor)
- [Hyper-V APIs](https://docs.microsoft.com/windows/win32/hyperv_2/hyper-v-startpage)
- [VirtIO Specification](https://docs.oasis-open.org/virtio/virtio/v1.1/csprd01/virtio-v1.1-csprd01.html)

### Community

- GitHub Issues: https://github.com/hypercore/hypercore-gaming/issues
- Discord: Join our community server
- Forum: https://forums.hypercore.com

### Tools

- Rust: https://rust-lang.org
- Electron: https://electronjs.org
- React: https://reactjs.org
- TypeScript: https://typescriptlang.org

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Disclaimer

This software is provided "as is", without warranty of any kind. GPU passthrough and virtualization features require compatible hardware and may not work on all systems. Always backup your data before using virtualization software.
