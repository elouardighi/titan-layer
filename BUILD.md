# HyperCore Gaming - Build Configuration

## Build Targets

### Windows (NSIS Installer)
- Architecture: x64
- Format: NSIS (Setup executable)
- Features:
  - Two-click installation
  - Desktop shortcut
  - Start menu shortcut
  - Uninstaller

### Development Build
- Architecture: x64
- Format: Directory (for testing)

## Build Process

```bash
# Install dependencies
npm install

# Build TypeScript
npm run build

# Build for Windows
npm run build:win
```

## Output Structure

```
dist/
├── hypercore-gaming-1.0.0.exe    # Windows installer
├── hypercore-gaming-1.0.0-full.nupkg  # Portable (optional)
└── resources/
    ├── app/
    │   ├── electron/
    │   │   ├── main.js
    │   │   ├── preload.js
    │   │   └── renderer/
    │   │       └── index.js
    │   ├── service/
    │   │   └── hypercore-service.exe
    │   └── package.json
    └── ...
```

## Signing

For production builds, code signing is recommended:

```bash
electron-builder --win --publish always --signing-cert "path\to\pfx" --signing-cert-password "password"
```

## Prerequisites

1. **Node.js** (v18 or higher)
2. **Rust** (for native service)
3. **Windows SDK** (for building native binaries)

## Environment Variables

- `NODE_ENV=production` for production builds
- `CI=true` for CI/CD builds

## Post-Build

After building, verify:
1. Installer runs without errors
2. Application launches successfully
3. Service starts correctly
4. Hardware detection works
5. All features are functional

## Troubleshooting

### Build fails on native modules
```bash
npm rebuild
```

### TypeScript errors
```bash
npx tsc --noEmit
```

### Service not starting
Check Windows event logs for errors.
