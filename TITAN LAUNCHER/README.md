<div align="center">
  <img src="assets/icon.png" width="112" alt="Titan Launcher icon" />
  <h1>Titan Launcher</h1>
  <p><strong>A proper desktop launcher for the larp Xbox Series → Windows compatibility layer.</strong></p>
  <p>Profiles, diagnostics, tuning and maintenance — one clean Electron app.</p>
</div>

---

Titan Launcher is a local front-end for the community **larp** package (the Xbox Series → Windows D3D12 compatibility layer for the title that ships as `game_scarlett_master.exe`). It does not include any game files, shaders or larp binaries. It discovers your own installation, validates it, and gives every documented setting a real control.

## Highlights

- **Automatic discovery** — finds `bin\larp.exe`, the game executable, `.rpf` packages, `ttdb_graphics.ttpf` and every runtime folder.
- **Readiness checks** — required vs. optional checks with the exact fix for every failure, including the AMD cache and NVIDIA shader-heap problems.
- **Launch profiles** — Series S (8–12 GB), Series X (16 GB+) and a Custom/direct profile. Each keeps its own `LARP_*` variables and INI values.
- **Launch modes** — run the bundled `series-s.cmd` / `series-x.cmd`, or launch `larp.exe` directly with your own arguments.
- **Live session output** — stdout/stderr are streamed into the Logs page and saved to a launcher log.
- **Shader preloading** — runs larp's documented `LARP_PRELOAD=1` pipeline pass, waits for it to finish, and optionally does it automatically before every launch so the menu hold is shorter.
- **Exit-code doctor** — decodes `0x887A0005`, `0xC0000005`, `0xC0000409`, `0x80000003` and friends, with the documented fixes.
- **Display & performance** — resolution, borderless/fullscreen/windowed, refresh rate, HDR10, exposure, stream budget, pipeline wait, DirectStorage workers/staging, preload threads, MFG unlocker, FG capture switch, shader leave-out list.
- **Input** — Raw Input controls mode, prompts, UI language, DualSense lightbar colour, adaptive triggers, trigger rumble, trainer hold.
- **Tools** — shader cache stats/clear, `nv-profile` 1024/2048/custom, `zip-logs`, save backup & restore, mods manager (`.dll`/`.asi`), built-in INI editor with automatic backups, release check and a hardware advisor.
- **Quality-of-life** — tray mode, custom frameless UI, keyboard shortcuts, accent themes, saved window bounds, and no telemetry of any kind.

## Screenshots

![Overview](docs/preview-overview.png)

| Performance | Tools |
| --- | --- |
| ![Performance](docs/preview-performance.png) | ![Tools](docs/preview-tools.png) |

## Requirements

- Windows 10/11 x64
- The **FULL** larp release package (the one containing `bin\larp.exe`, `series-s.cmd`, `series-x.cmd`, `dlss`, `fsr`, `D3D12` and `shader-replace`)
- Your own legally obtained copy of the game, unpacked with `game_scarlett_master.exe` and the `.rpf` packages
- Node.js 20+ only if you want to run or build from source

## Run from source

The quickest way on Windows: double-click **`run.bat`** (it prefers the built copy in `release\win-unpacked`, then falls back to `npm start`), or launch **`release\Titan-Launcher-1.0.2-portable.exe`**.

```powershell
cd "TITAN LAUNCHER"
npm install
npm start
```

If `npm start` says Electron is missing (npm 11+ can block package install scripts), run `npm approve-scripts electron` and `npm rebuild electron` once.

Useful scripts:

| Script | What it does |
| --- | --- |
| `npm start` | Launch the Electron app |
| `npm run icons` | Regenerate `assets/icon.png` / `icon.ico` from `scripts/make_icons.py` (needs Python + Pillow) |
| `npm run pack` | Build an unpacked app in `release/win-unpacked` |
| `npm run dist` | Build the NSIS installer and portable `.exe` in `release/` |

The generated installers are **unsigned**. Windows SmartScreen will warn on first run; choose *More info → Run anyway* or build and sign it with your own certificate.

## First launch

1. Open **Setup & paths** and point the launcher at the `Larp` folder (the one with `bin\larp.exe`). *Auto-detect* can scan a parent folder for you.
2. Point it at the game folder (the one with `game_scarlett_master.exe`).
3. Check the diagnostics report. The launcher will still open if something is missing, but it can only start the game when the required checks pass.
4. Pick a profile on **Performance** or in the hero card, then press **Launch**.

> The first in-game shader compilation can take several minutes. Input is held by larp until the on-screen counter reaches 100% — this is normal.

## Direct launch vs. stock scripts

Titan starts `bin\larp.exe` directly by default (the **Direct larp.exe** profile mode). It sets the same critical variables as the stock script — `LARP_CACHE_DIR`, `LARP_DATA_DIR`, `LARP_FRAME_RATE`, `LARP_DLSS_PATH`, `LARP_FSR_PATH` — then applies your profile variables and arguments on top.

Direct mode also reads the AMD fork's `options.ini` keys and maps them exactly like its launcher: `wave_lanes` → `LARP_HOST_MAX_WAVE`, `darner_mouse` → `LARP_MNK`, `fsr_fg_version` → `LARP_FSR_FG_VERSION`, `gpu_debug` → `LARP_D3D12_DRED`, `heap_first_lane` → `LARP_HEAP_FIRST_LANE`, `audio_gain`/`audio_reverb`, `byte_views`, `shader_replace`, plus `frame_rate` and `stream_budget`. Unknown keys are left in the file untouched instead of being rejected. The **AMD fork extras** card in Performance exposes the common ones.

The stock `series-s.cmd` / `series-x.cmd` call `bin\launch.ps1`, and that script **deletes every inherited `LARP_*` variable** before starting the game. That means profile settings, `options.ini` overrides from the launcher, and shader preload cannot reach the game in script mode. It also requires `game-dir.txt`. Use **Setup → Write game-dir.txt** if you intentionally launch through the stock scripts; direct mode does not need it.

Configs from launcher 1.0.0 are migrated to Direct on first load. You can switch a profile back to **Stock script (legacy)** in Settings → Launch profiles, but the launcher will warn you and preload will ask to switch to Direct first.

## Troubleshooting an instant "Session closed cleanly"

If the game process exits in under two seconds with code 0, Titan now reports **“Session ended immediately”** instead of a clean close. This usually meant `game-dir.txt` was missing (stock script mode) or the launch wrapper masked a PowerShell error with `pause`. Use Direct mode, then check:
- the launcher session log in `%APPDATA%\Titan Launcher\logs\`
- `Larp\logs\play.log`
- **Setup → Environment checks** for `options.ini` / `game-dir.txt` warnings

## Preload shaders

larp exposes `LARP_PRELOAD=1`: it replays the pipelines listed by earlier runs, writes the list and blobs, then exits before any input is accepted. Titan Launcher wraps that in three places:

- **Overview → Preload shaders** — one explicit pass.
- **Tools → Shader preloader** — same action plus the last result and cache stats.
- **Performance → Shader preload** — `LARP_PRELOAD_THREADS`, flush wait, and the *Preload before every launch* toggle.

With the toggle on, **Launch** first runs the preload pass, waits for it to exit cleanly, then starts the game. On an empty cache the preload is skipped, because the first normal launch is what creates the pipeline list. You can also press `Ctrl + Shift + P` for an explicit pass.

The preload run is a real game process: it may open a window, compile, and close itself. Use **Stop preload** if it hangs. After updating `larp.exe` or your GPU driver, clear the shader cache first.

## Where settings live

Titan Launcher stores everything in your Windows user profile, never inside the Larp package:

```
%APPDATA%\Titan Launcher\
├── config.json        # paths, profiles, preferences
├── backups\           # save archives and INI backups
└── logs\              # launcher session logs
```

`stream_budget` is patched into `Larp\options.ini` and `resolution` into `Larp\settings.ini` on launch **only** when you set a value and the file exists. Every write is preceded by a timestamped backup. You can disable patching in **Settings → Behaviour**.

## Keyboard shortcuts

| Shortcut | Action |
| --- | --- |
| `Ctrl + Enter` | Launch / stop the current profile |
| `Ctrl + Shift + P` | Run an explicit shader preload pass |
| `Ctrl + 1…7` | Jump to Overview, Setup, Performance, Input, Tools, Logs, Settings |
| `F5` | Re-run diagnostics and refresh tools |
| `Esc` | Close the open dialog |

## Safety model

- The renderer is sandboxed with `contextIsolation` and a narrow preload bridge — no Node.js in the UI.
- Everything destructive (cache clear, save restore, settings reset) goes through an explicit confirmation unless you turn that off.
- File operations are limited to the selected Larp/game folders and the launcher's own user-data folder.
- No analytics, no network calls except an optional GitHub release check from **Tools**.
- The only Windows setting it can open is **Graphics settings**, to make the High Performance GPU fix a one-click job.

## Credits & licence

- Launcher code: **MIT**.
- [larp](https://github.com/gamingwithhomie/larp) — GPL-3.0-or-later, based on [VIctory](https://github.com/Marvisak/VIctory) by Marvisak and the Community Enhanced Fork. Titan Launcher is an independent front-end and is not affiliated with the game's developer or publisher.
- **Inter** and **Space Grotesk** fonts are licensed under the SIL Open Font License. Licence texts are in `assets/fonts/`.
- Icons and the Titan mark are original, generated from `scripts/make_icons.py`.

**Titan Launcher ships no game files and no larp code.** You need your own copy of both.
