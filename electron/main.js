// TITAN LAYER - Electron main process (v1.0.1 shell)
// Spawns the Python gateway (titan.py serve), waits for :1234 health,
// loads the existing web dashboard in a frameless window, tray + quit cleanup.
const { app, BrowserWindow, Tray, Menu, nativeImage, dialog } = require('electron');
const { spawn } = require('child_process');
const http = require('http');
const path = require('path');
const fs = require('fs');

const HOST = '127.0.0.1';
const PORT = 1234;
const URL = `http://${HOST}:${PORT}`;

let win = null;
let tray = null;
let gateway = null;
let quitting = false;

function appRoot() {
  // packaged: resources/app ; dev: repo root (parent of electron/)
  if (app.isPackaged) return path.join(process.resourcesPath, 'app');
  return path.join(__dirname, '..');
}

function gatewayCmd() {
  const root = appRoot();
  const exe = path.join(root, 'TITAN LAYER.exe');
  if (app.isPackaged && fs.existsSync(exe)) {
    return { cmd: exe, args: [], cwd: root };
  }
  const py = process.env.PYTHON || 'python';
  return { cmd: py, args: ['titan.py', 'serve', '--host', HOST, '--port', String(PORT)], cwd: root };
}

function health() {
  return new Promise((resolve) => {
    const req = http.get(`${URL}/health`, (res) => {
      res.resume();
      resolve(res.statusCode === 200);
    });
    req.setTimeout(1500, () => { req.destroy(); resolve(false); });
    req.on('error', () => resolve(false));
  });
}

async function waitReady(timeoutMs = 90000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeoutMs) {
    if (await health()) return true;
    await new Promise((r) => setTimeout(r, 700));
  }
  return false;
}

async function startGateway() {
  if (await health()) return true; // already running (e.g. dev)
  const { cmd, args, cwd } = gatewayCmd();
  gateway = spawn(cmd, args, { cwd, stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true });
  gateway.stdout.on('data', (d) => process.stdout.write(`[gateway] ${d}`));
  gateway.stderr.on('data', (d) => process.stderr.write(`[gateway] ${d}`));
  gateway.on('exit', (code) => {
    console.log(`[titan] gateway exited (${code})`);
    gateway = null;
  });
  return waitReady();
}

function stopGateway() {
  if (!gateway) return;
  try { gateway.kill(); } catch (_) {}
  gateway = null;
}

function createWindow() {
  win = new BrowserWindow({
    width: 1440,
    height: 920,
    minWidth: 1100,
    minHeight: 720,
    title: 'TITAN LAYER',
    backgroundColor: '#0b0d12',
    autoHideMenuBar: true,
    icon: path.join(appRoot(), 'assets', 'titan-layer.png'),
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });
  win.loadURL(URL);
  win.on('close', (e) => {
    if (!quitting) {
      e.preventDefault();
      win.hide();
    }
  });
  win.on('closed', () => { win = null; });
}

function createTray() {
  const iconPath = path.join(appRoot(), 'assets', 'titan-tray.png');
  if (!fs.existsSync(iconPath)) return;
  tray = new Tray(nativeImage.createFromPath(iconPath));
  tray.setToolTip('TITAN LAYER');
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: 'Show TITAN LAYER', click: () => { if (!win) createWindow(); win.show(); win.focus(); } },
    { type: 'separator' },
    { label: 'Quit', click: () => { quitting = true; app.quit(); } },
  ]));
  tray.on('click', () => { if (!win) createWindow(); win.show(); win.focus(); });
}

const gotLock = app.requestSingleInstanceLock();
if (!gotLock) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (win) { win.show(); win.focus(); }
  });

  app.whenReady().then(async () => {
    createWindow();
    createTray();
    const ok = await startGateway();
    if (win) {
      if (ok) win.loadURL(URL);
      else {
        win.loadURL('data:text/html,' + encodeURIComponent(
          '<body style="background:#0b0d12;color:#e6edf3;font-family:Segoe UI;padding:40px">'
          + '<h2>TITAN gateway starting…</h2><p>Waiting for http://127.0.0.1:1234 — if this persists, check that Python 3.12+ is installed (dev mode) or restart the app.</p></body>'));
      }
    }
    app.on('activate', () => {
      if (BrowserWindow.getAllWindows().length === 0) createWindow();
    });
  });

  app.on('before-quit', () => { quitting = true; stopGateway(); });
  app.on('window-all-closed', () => {
    stopGateway();
    if (process.platform !== 'darwin') app.quit();
  });
}
