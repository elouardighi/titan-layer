'use strict';

const { app, BrowserWindow, ipcMain, dialog, shell, Menu, Tray, nativeImage, screen } = require('electron');
const fs = require('fs');
const fsp = require('fs/promises');
const path = require('path');

const { Store } = require('./lib/store');
const system = require('./lib/system');
const install = require('./lib/install');
const { Launcher } = require('./lib/launcher');
const { exists } = require('./lib/util');

const APP_ROOT = path.join(__dirname, '..');
const ASSETS = path.join(APP_ROOT, 'assets');
const APP_HTML = path.join(APP_ROOT, 'app', 'index.html');
const SHOT_MODE = process.argv.includes('--screenshot');
const SHOT_PAGES = ['overview', 'setup', 'performance', 'input', 'tools', 'logs', 'settings'];
const SHOT_DIR = process.env.TITAN_SHOT_DIR || path.join(APP_ROOT, 'screenshots');

if (process.env.TITAN_USER_DATA) {
  app.setPath('userData', path.resolve(process.env.TITAN_USER_DATA));
}

let win = null;
let tray = null;
let store = null;
let launcher = null;
let isQuitting = false;
let closeToTrayHintShown = false;
let refreshTray = null;

const gotLock = SHOT_MODE || app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (!win) return;
    if (win.isMinimized()) win.restore();
    win.show();
    win.focus();
  });
}

app.commandLine.appendSwitch('disable-features', 'CalculateNativeWinOcclusion');

function send(channel, payload) {
  if (win && !win.isDestroyed()) win.webContents.send(channel, payload);
}

function asset(name) {
  return path.join(ASSETS, name);
}

function readWindowBounds() {
  const prefs = store.get().prefs.window || {};
  const area = screen.getPrimaryDisplay().workArea;
  const width = Math.min(Number(prefs.width) || 1460, area.width);
  const height = Math.min(Number(prefs.height) || 940, area.height);
  let x = Number.isFinite(prefs.x) ? prefs.x : Math.round(area.x + (area.width - width) / 2);
  let y = Number.isFinite(prefs.y) ? prefs.y : Math.round(area.y + (area.height - height) / 2);
  x = Math.max(area.x - 40, Math.min(x, area.x + area.width - 200));
  y = Math.max(area.y - 10, Math.min(y, area.y + area.height - 120));
  return { width, height, x, y, maximized: !!prefs.maximized };
}

function saveWindowBounds() {
  if (!win || !store || win.isDestroyed()) return;
  const maximized = win.isMaximized();
  if (!maximized) {
    const bounds = win.getBounds();
    store.get().prefs.window = {
      width: bounds.width,
      height: bounds.height,
      x: bounds.x,
      y: bounds.y,
      maximized: false,
    };
  } else {
    store.get().prefs.window.maximized = true;
  }
  try {
    fs.writeFileSync(store.file, JSON.stringify(store.get(), null, 2));
  } catch {
    /* best effort on shutdown */
  }
}

function createWindow() {
  const bounds = readWindowBounds();
  win = new BrowserWindow({
    width: bounds.width,
    height: bounds.height,
    x: bounds.x,
    y: bounds.y,
    minWidth: 1120,
    minHeight: 720,
    show: false,
    frame: false,
    roundedCorners: true,
    hasShadow: true,
    backgroundColor: '#07080c',
    title: 'Titan Launcher',
    icon: asset('icon.png'),
    paintWhenInitiallyHidden: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      spellcheck: false,
      devTools: !app.isPackaged || SHOT_MODE,
      backgroundThrottling: false,
    },
  });

  const query = SHOT_MODE ? { query: { page: 'overview', shot: '1' } } : undefined;
  win.loadFile(APP_HTML, query);

  win.once('ready-to-show', () => {
    if (SHOT_MODE) {
      win.showInactive();
      return;
    }
    if (bounds.maximized) win.maximize();
    win.show();
    win.focus();
  });

  win.on('maximize', () => send('win:maximized', true));
  win.on('unmaximize', () => send('win:maximized', false));

  win.on('close', (event) => {
    saveWindowBounds();
    const closeToTray = store.get().prefs.closeToTray;
    if (!isQuitting && closeToTray && tray) {
      event.preventDefault();
      win.hide();
      if (!closeToTrayHintShown) {
        closeToTrayHintShown = true;
        tray.displayBalloon?.({
          title: 'Titan Launcher is still running',
          content: 'Use the tray icon to reopen the launcher or quit completely.',
          iconType: 'info',
        });
      }
    }
  });

  win.on('closed', () => {
    win = null;
  });

  if (SHOT_MODE) setupScreenshotRun();
}

function createTray() {
  try {
    const image = nativeImage.createFromPath(asset('tray.png'));
    if (image.isEmpty()) return;
    tray = new Tray(image);
    tray.setToolTip('Titan Launcher');
    const rebuild = () =>
      tray.setContextMenu(
        Menu.buildFromTemplate([
          {
            label: 'Open Titan Launcher',
            click: () => {
              if (!win) return;
              win.show();
              win.focus();
            },
          },
          {
            label: `Play · ${store.get().profiles[store.get().activeProfile]?.label || 'Series X'}`,
            click: async () => {
              const result = await launcher.start(store.get().activeProfile);
              send('tray:launch', result);
            },
          },
          { type: 'separator' },
          {
            label: 'Open logs folder',
            click: () => {
              const root = install.normalizeRoot(store.get().launcherRoot);
              if (root) shell.openPath(path.join(root, 'logs'));
            },
          },
          { type: 'separator' },
          {
            label: 'Quit',
            click: () => {
              isQuitting = true;
              app.quit();
            },
          },
        ]),
      );
    rebuild();
    refreshTray = rebuild;
    tray.on('click', () => {
      if (!win) return;
      if (win.isVisible()) win.focus();
      else win.show();
    });
  } catch {
    tray = null;
  }
}

function registerIpc() {
  ipcMain.handle('app:info', () => ({
    name: app.getName(),
    version: app.getVersion(),
    electron: process.versions.electron,
    chrome: process.versions.chrome,
    node: process.versions.node,
    platform: process.platform,
    arch: process.arch,
    packaged: app.isPackaged,
    userData: app.getPath('userData'),
    configPath: path.join(app.getPath('userData'), 'config.json'),
    logDir: path.join(app.getPath('userData'), 'logs'),
    backupDir: path.join(app.getPath('userData'), 'backups'),
  }));

  ipcMain.handle('app:openExternal', async (_event, url) => {
    try {
      const parsed = new URL(String(url));
      if (!['https:', 'http:'].includes(parsed.protocol)) return { ok: false, error: 'Blocked URL protocol.' };
      await shell.openExternal(parsed.toString());
      return { ok: true };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('app:openWindowsGraphics', async () => {
    try {
      await shell.openExternal('ms-settings:display-advancedgraphics');
      return { ok: true };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('app:openPath', async (_event, target) => {
    try {
      const resolved = path.resolve(String(target));
      if (!exists(resolved)) return { ok: false, error: 'That folder does not exist yet.' };
      const error = await shell.openPath(resolved);
      return error ? { ok: false, error } : { ok: true };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('app:showItem', async (_event, target) => {
    try {
      shell.showItemInFolder(path.resolve(String(target)));
      return { ok: true };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('win:minimize', () => win?.minimize());
  ipcMain.handle('win:toggleMaximize', () => {
    if (!win) return false;
    if (win.isMaximized()) win.unmaximize();
    else win.maximize();
    return win.isMaximized();
  });
  ipcMain.handle('win:close', () => win?.close());
  ipcMain.handle('win:isMaximized', () => !!win?.isMaximized());

  ipcMain.handle('config:get', () => store.get());
  ipcMain.handle('config:save', async (_event, next) => {
    try {
      const current = store.get();
      const incoming = next && typeof next === 'object' ? next : {};
      // Window bounds are owned by the main process; never let a stale renderer copy reset them.
      if (current.prefs?.window) {
        incoming.prefs = { ...(incoming.prefs || {}), window: current.prefs.window };
      }
      // Preload results are written by the launcher; don't let a stale renderer copy erase them.
      if (current.lastPreload) incoming.lastPreload = current.lastPreload;
      if (Array.isArray(current.preloadHistory) && current.preloadHistory.length) {
        incoming.preloadHistory = current.preloadHistory;
      }
      const saved = await store.save(incoming);
      refreshTray?.();
      return { ok: true, config: saved };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });
  ipcMain.handle('config:reset', async () => {
    const saved = await store.reset();
    refreshTray?.();
    return { ok: true, config: saved };
  });
  ipcMain.handle('config:reveal', async () => {
    const file = path.join(app.getPath('userData'), 'config.json');
    if (exists(file)) shell.showItemInFolder(file);
    else await shell.openPath(app.getPath('userData'));
    return { ok: true };
  });

  ipcMain.handle('dialog:pickFolder', async (_event, options = {}) => {
    const result = await dialog.showOpenDialog(win, {
      title: options.title || 'Select a folder',
      defaultPath: options.defaultPath && exists(options.defaultPath) ? options.defaultPath : undefined,
      properties: ['openDirectory'],
      buttonLabel: options.buttonLabel || 'Select folder',
    });
    return result.canceled ? null : result.filePaths[0];
  });

  ipcMain.handle('dialog:pickFile', async (_event, options = {}) => {
    const result = await dialog.showOpenDialog(win, {
      title: options.title || 'Select a file',
      defaultPath: options.defaultPath && exists(options.defaultPath) ? options.defaultPath : undefined,
      properties: ['openFile'],
      filters: options.filters,
    });
    return result.canceled ? null : result.filePaths[0];
  });

  ipcMain.handle('system:hardware', async (_event, force) => {
    try {
      return await system.hardware(!!force);
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('system:update', async (_event, force) => {
    try {
      return await system.checkUpdate(!!force);
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('install:validate', async (_event, payload = {}) => {
    try {
      const config = store.get();
      const candidate = payload.launcherRoot ?? config.launcherRoot;
      const normalized = install.normalizeRoot(candidate);
      let gameSource = payload.gameRoot ?? config.gameRoot;
      let game = install.detectGameRoot(gameSource);
      if (!game && normalized) {
        const gd = install.readGameDir(normalized);
        if (gd?.path) game = install.detectGameRoot(gd.path);
      }
      if (!game && normalized) {
        game = install.detectGameRoot(normalized) || install.detectGameRoot(path.dirname(normalized));
      }
      const result = install.check(normalized, game);
      return {
        ...result,
        installReady: result.ok,
        ok: true,
        normalizedRoot: normalized,
        normalizedGameRoot: game,
        providedRoot: candidate || null,
        providedGameRoot: gameSource || null,
      };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('install:autoDetect', async (_event, folder) => {
    try {
      let normalized = install.normalizeRoot(folder);
      if (!normalized) {
        const queue = [{ dir: path.resolve(folder), depth: 0 }];
        while (queue.length && !normalized) {
          const { dir, depth } = queue.shift();
          let entries = [];
          try {
            entries = fs.readdirSync(dir, { withFileTypes: true });
          } catch {
            continue;
          }
          normalized = install.normalizeRoot(dir);
          if (normalized) break;
          if (depth < 2) {
            for (const entry of entries) {
              if (entry.isDirectory()) queue.push({ dir: path.join(dir, entry.name), depth: depth + 1 });
            }
          }
        }
      }
      if (!normalized) return { ok: false, error: 'bin\\larp.exe was not found under that folder.' };
      const game =
        install.detectGameRoot(path.dirname(normalized)) ||
        install.detectGameRoot(normalized) ||
        install.detectGameRoot(store.get().gameRoot);
      return {
        ok: true,
        normalizedRoot: normalized,
        normalizedGameRoot: game,
        validation: install.check(normalized, game),
      };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('install:runConfigure', async () => {
    try {
      const root = install.normalizeRoot(store.get().launcherRoot);
      return install.runConfigure(root);
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('install:writeGameDir', async () => {
    try {
      const config = store.get();
      const root = install.normalizeRoot(config.launcherRoot);
      const game = install.detectGameRoot(config.gameRoot);
      return await install.writeGameDir(root, game);
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('launch:start', async (_event, profileId, options) => {
    try {
      const result = await launcher.start(profileId || store.get().activeProfile, options || {});
      return result;
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });
  ipcMain.handle('launch:stop', () => launcher.stop());
  ipcMain.handle('launch:status', () => launcher.getStatus());

  ipcMain.handle('tools:cacheStats', () => {
    try {
      const root = install.normalizeRoot(store.get().launcherRoot);
      return { ok: true, ...install.cacheStats(root) };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('tools:clearCache', async () => {
    try {
      const root = install.normalizeRoot(store.get().launcherRoot);
      return { ok: true, ...(await install.clearCache(root)) };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('tools:nvProfile', async (_event, mb) => {
    try {
      const root = install.normalizeRoot(store.get().launcherRoot);
      return { ...(await install.nvProfile(root, mb)), ok: true };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('tools:zipLogs', async () => {
    try {
      const root = install.normalizeRoot(store.get().launcherRoot);
      return await install.zipLogs(root);
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('tools:iniList', () => {
    try {
      const root = install.normalizeRoot(store.get().launcherRoot);
      return { ok: true, files: install.listIni(root) };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('tools:iniRead', (_event, file) => {
    try {
      const root = install.normalizeRoot(store.get().launcherRoot);
      return { ok: true, text: install.readTextFile(file, root) };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('tools:iniWrite', async (_event, file, text) => {
    try {
      const root = install.normalizeRoot(store.get().launcherRoot);
      const result = await install.writeTextFile(file, text, root, path.join(app.getPath('userData'), 'backups'));
      return { ok: true, ...result };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('tools:logsList', () => {
    try {
      const root = install.normalizeRoot(store.get().launcherRoot);
      return { ok: true, files: install.listLogs(root) };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('tools:logRead', (_event, file) => {
    try {
      const root = install.normalizeRoot(store.get().launcherRoot);
      return { ok: true, ...install.readLog(root, file) };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('tools:modsList', () => {
    try {
      const root = install.normalizeRoot(store.get().launcherRoot);
      return { ok: true, ...install.modsState(root) };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('tools:modToggle', async (_event, name, enabled) => {
    try {
      const root = install.normalizeRoot(store.get().launcherRoot);
      return { ok: true, ...(await install.toggleMod(root, name, !!enabled)) };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('tools:backupList', async () => {
    try {
      const dir = path.join(app.getPath('userData'), 'backups');
      return { ok: true, backups: await install.listBackups(dir) };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('tools:backupCreate', async () => {
    try {
      const config = store.get();
      const root = install.normalizeRoot(config.launcherRoot);
      const game = install.detectGameRoot(config.gameRoot);
      const dir = path.join(app.getPath('userData'), 'backups');
      const result = await install.createBackup(root, game, dir);
      return { ok: true, ...result };
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('tools:backupRestore', async (_event, file) => {
    try {
      const config = store.get();
      const root = install.normalizeRoot(config.launcherRoot);
      const game = install.detectGameRoot(config.gameRoot);
      const dir = path.join(app.getPath('userData'), 'backups');
      return await install.restoreBackup(root, game, dir, file);
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('tools:backupDelete', async (_event, file) => {
    try {
      const dir = path.join(app.getPath('userData'), 'backups');
      return await install.deleteBackup(dir, file);
    } catch (error) {
      return { ok: false, error: error.message };
    }
  });

  ipcMain.handle('tools:exitCodes', () => ({ ok: true, codes: install.EXIT_CODES }));

  ipcMain.handle('tools:openUserDir', async (_event, kind) => {
    const base =
      kind === 'logs'
        ? path.join(app.getPath('userData'), 'logs')
        : kind === 'backups'
          ? path.join(app.getPath('userData'), 'backups')
          : app.getPath('userData');
    await fsp.mkdir(base, { recursive: true });
    const error = await shell.openPath(base);
    return error ? { ok: false, error } : { ok: true };
  });
}

// ---------- screenshot / self-test harness ----------

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function waitForRendererReady() {
  const deadline = Date.now() + 15_000;
  while (Date.now() < deadline) {
    try {
      const ready = await win.webContents.executeJavaScript('!!(window.__titanGo && window.__titanReady)', true);
      if (ready) return true;
    } catch {
      /* not ready */
    }
    await sleep(200);
  }
  return false;
}

function setupScreenshotRun() {
  const errors = [];
  const logs = [];
  win.webContents.on('console-message', (_event, level, message, line, source) => {
    let lvl = level;
    let msg = message;
    let ln = line;
    let src = source;
    if (level && typeof level === 'object') {
      const details = level;
      lvl = details.level;
      msg = details.message;
      ln = details.lineNumber;
      src = details.sourceId;
    }
    logs.push({ level: lvl, message: msg, line: ln, source: src });
    if (Number(lvl) >= 2) errors.push(`${msg} (${src}:${ln})`);
  });
  win.webContents.on('render-process-gone', (_event, details) => {
    errors.push(`renderer gone: ${details.reason}`);
  });
  win.webContents.on('did-fail-load', (_event, code, description) => {
    errors.push(`did-fail-load ${code} ${description}`);
  });

  win.webContents.once('did-finish-load', async () => {
    try {
      const ready = await waitForRendererReady();
      if (!ready) errors.push('renderer did not signal ready');
      await sleep(900);
      const outDir = SHOT_DIR;
      await fsp.mkdir(outDir, { recursive: true });

      for (const page of SHOT_PAGES) {
        await win.webContents.executeJavaScript(`window.__titanGo && window.__titanGo(${JSON.stringify(page)})`, true);
        await sleep(650);
        const image = await win.webContents.capturePage();
        await fsp.writeFile(path.join(outDir, `${page}.png`), image.toPNG());
      }

      const scenes = [
        { name: 'profile-picker', page: 'overview', click: '[data-action="openProfiles"]' },
        { name: 'mods-manager', page: 'input', click: '[data-action="mods:manage"]' },
        { name: 'ini-editor', page: 'tools', click: '[data-action="ini:open"]' },
        { name: 'backup-manager', page: 'tools', click: '[data-action="backup:manage"]' },
        { name: 'about', page: 'overview', click: '[data-action="about"]' },
        { name: 'custom-heap', page: 'performance', click: '[data-action="heap:run"][data-mb="custom"]' },
      ];
      for (const scene of scenes) {
        await win.webContents.executeJavaScript(
          `(() => { const close = document.querySelector('[data-action="modal:close"]'); if (close) close.click(); window.__titanGo(${JSON.stringify(scene.page)}); })()`,
          true,
        );
        await sleep(700);
        await win.webContents.executeJavaScript(
          `(() => { const el = document.querySelector(${JSON.stringify(scene.click)}); if (el) el.click(); return !!el; })()`,
          true,
        );
        await sleep(900);
        const image = await win.webContents.capturePage();
        await fsp.writeFile(path.join(outDir, `modal-${scene.name}.png`), image.toPNG());
      }
      await win.webContents.executeJavaScript(
        `(() => { const close = document.querySelector('[data-action="modal:close"]'); if (close) close.click(); window.__titanGo('overview'); })()`,
        true,
      );

      const navTest = await win.webContents.executeJavaScript(
        `(async () => {
          const out = [];
          for (const el of document.querySelectorAll('.nav-item[data-nav]')) {
            el.click();
            await new Promise((resolve) => setTimeout(resolve, 140));
            out.push({ want: el.dataset.nav, got: window.__titanReport().page });
          }
          return out;
        })()`,
        true,
      );
      for (const item of navTest || []) {
        if (item.want !== item.got) errors.push(`nav click ${item.want} opened ${item.got}`);
      }
      console.log('TITAN_NAV_TEST ' + JSON.stringify(navTest));
      await sleep(500);
      const report = await win.webContents.executeJavaScript('window.__titanReport ? window.__titanReport() : null', true);
      console.log('TITAN_SHOT_REPORT ' + JSON.stringify({ errors, report, console: logs.filter((l) => l.level >= 2) }));
      app.exit(errors.length ? 1 : 0);
    } catch (error) {
      console.error('TITAN_SHOT_FAIL', error);
      app.exit(2);
    }
  });
}

// ---------- lifecycle ----------

app.whenReady().then(async () => {
  app.setAppUserModelId('com.titan.launcher');
  Menu.setApplicationMenu(null);

  store = new Store(app.getPath('userData'));
  launcher = new Launcher({
    store,
    logDir: path.join(app.getPath('userData'), 'logs'),
    backupDir: path.join(app.getPath('userData'), 'backups'),
    onEvent: (event) => send('launch:event', event),
  });

  registerIpc();
  createWindow();
  if (!SHOT_MODE) createTray();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('before-quit', () => {
  isQuitting = true;
  saveWindowBounds();
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin' && !SHOT_MODE) app.quit();
});
