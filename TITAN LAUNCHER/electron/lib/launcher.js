'use strict';

const fs = require('fs');
const fsp = require('fs/promises');
const path = require('path');
const { spawn, execFile } = require('child_process');
const install = require('./install');
const { exists, stripAnsi, isInside, timestampName } = require('./util');

const MAX_LINES = 600;

class Launcher {
  constructor({ store, onEvent, logDir, backupDir }) {
    this.store = store;
    this.onEvent = onEvent || (() => {});
    this.logDir = logDir;
    this.backupDir = backupDir;
    this.proc = null;
    this.lines = [];
    this.status = {
      running: false,
      purpose: null,
      profileId: null,
      profileLabel: null,
      pid: null,
      startedAt: null,
      endedAt: null,
      exitCode: null,
      lastError: null,
      explanation: null,
      stoppedByUser: false,
      mode: null,
      command: null,
      notes: [],
    };
    this.logStream = null;
    this.playStream = null;
  }

  getStatus() {
    return {
      ...this.status,
      durationMs: this.status.startedAt
        ? (this.status.endedAt ? new Date(this.status.endedAt) : new Date()) - new Date(this.status.startedAt)
        : 0,
      lastLines: this.lines.slice(-160),
    };
  }

  emit(event) {
    try {
      this.onEvent(event);
    } catch {
      /* renderer may be gone */
    }
  }

  record(stream, chunk) {
    const text = stripAnsi(String(chunk)).replace(/\r\n/g, '\n').replace(/\r/g, '\n');
    const rows = text.split('\n').filter((line, index, arr) => line.length > 0 || index < arr.length - 1);
    if (!rows.length) return;
    const at = new Date().toISOString();
    for (const line of rows) {
      this.lines.push({ stream, line, at });
    }
    if (this.lines.length > MAX_LINES) this.lines.splice(0, this.lines.length - MAX_LINES);
    if (this.logStream) {
      for (const line of rows) this.logStream.write(`[${at}] [${stream}] ${line}\n`);
    }
    if (this.playStream) {
      if (stream === 'out' || stream === 'err') {
        for (const line of rows) this.playStream.write(`${line}\n`);
      }
    }
    this.emit({ type: 'output', stream, lines: rows, at, status: this.getStatus() });
  }

  async start(profileId, options = {}) {
    if (this.proc) return { ok: false, error: 'A game session is already running.' };
    const preload = !!options.preload;
    const config = this.store.get();
    const root = install.normalizeRoot(config.launcherRoot);
    if (!root) return { ok: false, error: 'Set the launcher folder first (it must contain bin\\larp.exe).' };
    const exe = path.join(root, 'bin', 'larp.exe');
    if (!exists(exe)) return { ok: false, error: 'bin\\larp.exe was not found in the launcher folder.' };

    const profile = config.profiles[profileId] || config.profiles[config.activeProfile] || config.profiles['series-x'];
    if (!profile) return { ok: false, error: 'Launch profile not found.' };

    const notes = [];
    if (profile.mode !== 'direct') {
      const gameDirFile = path.join(root, 'game-dir.txt');
      if (!exists(gameDirFile)) {
        const gameDir = install.detectGameRoot(config.gameRoot);
        if (gameDir) {
          try {
            await install.writeGameDir(root, gameDir);
            notes.push(`Wrote game-dir.txt for the stock launch script: ${gameDir}`);
          } catch (error) {
            notes.push(`Could not write game-dir.txt: ${error.message}`);
          }
        }
      }
    }
    if (config.prefs.patchIni) {
      try {
        const patched = await install.applyProfileIni(root, profile, this.backupDir);
        for (const item of patched) {
          notes.push(
            item.applied
              ? `Patched ${item.file}: ${item.key} = ${item.value}`
              : `Skipped ${item.file}: ${item.reason}`,
          );
        }
      } catch (error) {
        notes.push(`INI patch failed: ${error.message}`);
      }
    }

    let command = exe;
    let args = [];
    let mode = 'direct';
    let verbatim = false;
    let frameRate = '60';
    let streamBudget = 'default';
    let playLog = null;
    let directOptions = null;

    if (preload && profile.mode !== 'direct') {
      return {
        ok: false,
        error: 'Shader preload needs Direct launch mode. The stock series-*.cmd clears every LARP_* variable, including LARP_PRELOAD.',
      };
    }

    if (profile.mode === 'direct') {
      let gameDir = install.detectGameRoot(config.gameRoot);
      if (!gameDir) {
        const gd = install.readGameDir(root);
        if (gd?.path) gameDir = install.detectGameRoot(gd.path);
      }
      if (!gameDir) return { ok: false, error: 'Set the game folder in Setup → paths first.' };
      const title = path.join(gameDir, 'game_scarlett_master.exe');
      if (!exists(title)) {
        return { ok: false, error: `game_scarlett_master.exe was not found in ${gameDir}.` };
      }
      const opts = install.readLaunchOptions(root);
      if (!opts.ok) return { ok: false, error: opts.error };
      directOptions = opts;
      frameRate = opts.frame_rate;
      streamBudget = opts.stream_budget;

      const profileFrame = String(profile.ini?.frame_rate || '').trim();
      if (profileFrame) {
        if (!['30', '40', '60'].includes(profileFrame)) {
          return { ok: false, error: `Frame-rate cap must be 30, 40 or 60 (got ${profileFrame}).` };
        }
        frameRate = profileFrame;
      }
      const profileBudget = String(profile.ini?.stream_budget || '').trim();
      if (profileBudget) {
        if (!/^(default|[1-9][0-9]{0,6})$/.test(profileBudget)) {
          return { ok: false, error: `Stream budget must be "default" or a number of MB (got ${profileBudget}).` };
        }
        streamBudget = profileBudget;
      }

      args = ['run', title, '--execute'];
      if (profileId === 'series-s') args.push('--console', 'series-s');
      if (streamBudget !== 'default') args.push('--stream-budget', streamBudget);
      if (Array.isArray(profile.args) && profile.args.length) args.push(...profile.args);
      args.push('--', '-skipToIIS');
      playLog = path.join(root, 'logs', 'play.log');
      notes.push(`Direct launch: ${title}`);
      notes.push(`options.ini: frame_rate=${frameRate}, stream_budget=${streamBudget}`);
      if (opts.ignored?.length) {
        notes.push(`options.ini: left ${opts.ignored.length} extra key${opts.ignored.length === 1 ? '' : 's'} intact (${opts.ignored.slice(0, 4).join(', ')}${opts.ignored.length > 4 ? '…' : ''})`);
      }
    } else {
      const ps1 = path.join(root, 'bin', 'launch.ps1');
      const scriptName = path.basename(String(profile.script || 'series-x.cmd'));
      if (exists(ps1)) {
        command = 'powershell.exe';
        args = ['-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ps1];
        if (profileId === 'series-s') args.push('-SeriesS');
        mode = 'script';
        notes.push('Stock launch.ps1 clears every inherited LARP_* variable — launcher settings and preload are ignored in script mode.');
        if (Array.isArray(profile.args) && profile.args.length) {
          notes.push('Extra launch arguments are ignored in script mode.');
        }
      } else if (/^[a-z0-9._-]+\.(cmd|bat)$/i.test(scriptName)) {
        const scriptPath = path.join(root, scriptName);
        if (exists(scriptPath) && isInside(root, scriptPath)) {
          const quote = (value) => `"${String(value).replace(/"/g, '""')}"`;
          const inner = `${quote(scriptPath)}${(profile.args || []).map((arg) => ` ${quote(arg)}`).join('')}`;
          command = 'cmd.exe';
          args = ['/d', '/s', '/c', `"${inner}"`];
          mode = 'script';
          verbatim = true;
          notes.push('Stock series script clears every inherited LARP_* variable — launcher settings and preload are ignored in script mode.');
        } else {
          return { ok: false, error: `${scriptName} was not found. Switch the profile to Direct larp.exe.` };
        }
      } else {
        return { ok: false, error: 'The launch script was not found. Switch the profile to Direct larp.exe.' };
      }
    }

    const env = { ...process.env };
    for (const key of Object.keys(env)) {
      if (key.startsWith('LARP_')) delete env[key];
    }
    if (profile.mode === 'direct') {
      env.LARP_CACHE_DIR = path.join(root, 'cache');
      env.LARP_DATA_DIR = path.join(root, 'data');
      env.LARP_FRAME_RATE = frameRate;
      env.LARP_DLSS_PATH = path.join(root, 'bin', 'dlss');
      env.LARP_FSR_PATH = path.join(root, 'bin', 'fsr');
      if (directOptions) {
        if (directOptions.wave_lanes !== 'default') env.LARP_HOST_MAX_WAVE = directOptions.wave_lanes;
        if (directOptions.darner_mouse === 'on') env.LARP_MNK = '1';
        if (directOptions.fsr_fg_version !== 'default') env.LARP_FSR_FG_VERSION = directOptions.fsr_fg_version;
        if (directOptions.gpu_debug === 'on') env.LARP_D3D12_DRED = '1';
        if (directOptions.mesh_counts === 'exact') env.LARP_MESH_COUNTS = 'exact';
        if (directOptions.heap_first_lane === 'on') env.LARP_HEAP_FIRST_LANE = '1';
        if (directOptions.heap_first_lane === 'off') env.LARP_HEAP_FIRST_LANE = '0';
        if (directOptions.audio_gain !== 'default') env.LARP_DSP_GAIN = directOptions.audio_gain;
        if (directOptions.audio_reverb === 'off') env.LARP_DSP_CONVOLVE = '0';
        if (directOptions.byte_views === 'off') env.LARP_BYTE_VIEWS = '0';
        if (directOptions.shader_replace === 'off') env.LARP_SHADER_REPLACE = '0';
      }
    }
    for (const [key, value] of Object.entries(profile.env || {})) {
      if (value === '' || value === null || value === undefined) delete env[key];
      else env[key] = String(value);
    }
    env.TITAN_LAUNCHER = '1';
    env.TITAN_LAUNCHER_PROFILE = profileId;
    if (preload) {
      const flush = Math.min(120, Math.max(1, Number(config.prefs?.preloadFlushSeconds) || 10));
      env.LARP_PRELOAD = '1';
      env.LARP_PRELOAD_FLUSH_S = String(flush);
      notes.push(`Preload pass: LARP_PRELOAD=1, flush wait ${flush}s`);
    }

    try {
      await fsp.mkdir(this.logDir, { recursive: true });
    } catch {
      /* ignore */
    }
    const logFile = path.join(this.logDir, `launch-${timestampName()}.log`);
    try {
      this.logStream = fs.createWriteStream(logFile, { flags: 'a' });
      this.logStream.write(`# Titan Launcher session ${new Date().toISOString()}\n`);
      this.logStream.write(`# profile=${profileId} mode=${mode} purpose=${preload ? 'preload' : 'game'}\n`);
      this.logStream.write(`# command=${command} ${args.join(' ')}\n`);
    } catch {
      this.logStream = null;
    }
    if (playLog) {
      try {
        await fsp.mkdir(path.dirname(playLog), { recursive: true });
        this.playStream = fs.createWriteStream(playLog, { flags: 'w' });
      } catch {
        this.playStream = null;
      }
    } else {
      this.playStream = null;
    }

    this.lines = [];
    this.record('info', `${preload ? 'Preloading pipelines for' : 'Launching'} ${profile.label || profileId} (${mode})`);
    this.record('info', `cwd: ${root}`);
    for (const note of notes) this.record('info', note);

    let child;
    try {
      child = spawn(command, args, {
        cwd: root,
        env,
        windowsHide: true,
        windowsVerbatimArguments: verbatim,
        stdio: ['ignore', 'pipe', 'pipe'],
      });
    } catch (error) {
      this.status.lastError = String(error.message || error);
      if (this.logStream) {
        this.logStream.end();
        this.logStream = null;
      }
      if (this.playStream) {
        this.playStream.end();
        this.playStream = null;
      }
      return { ok: false, error: this.status.lastError };
    }

    this.proc = child;
    this.status = {
      running: true,
      purpose: preload ? 'preload' : 'game',
      profileId,
      profileLabel: profile.label || profileId,
      pid: child.pid || null,
      startedAt: new Date().toISOString(),
      endedAt: null,
      exitCode: null,
      lastError: null,
      explanation: null,
      stoppedByUser: false,
      mode,
      command: `${command}`,
      notes,
      logFile,
    };

    child.stdout?.setEncoding('utf8');
    child.stderr?.setEncoding('utf8');
    child.stdout?.on('data', (chunk) => this.record('out', chunk));
    child.stderr?.on('data', (chunk) => this.record('err', chunk));

    child.on('error', (error) => {
      this.status.lastError = String(error.message || error);
      this.record('err', this.status.lastError);
    });

    child.on('close', (code, signal) => {
      this.proc = null;
      const explanation = signal ? null : install.explainExit(code);
      this.status = {
        ...this.status,
        running: false,
        endedAt: new Date().toISOString(),
        exitCode: code,
        explanation,
      };
      if (signal) {
        this.record('info', `Process terminated by signal ${signal}.`);
      } else {
        this.record('info', `Process exited with code ${code}${explanation ? ` — ${explanation.title}` : ''}.`);
      }
      if (this.logStream) {
        this.logStream.end();
        this.logStream = null;
      }
      if (this.playStream) {
        this.playStream.end();
        this.playStream = null;
      }
      this.status.logFile = logFile;

      const durationMs =
        this.status.startedAt && this.status.endedAt
          ? new Date(this.status.endedAt) - new Date(this.status.startedAt)
          : 0;
      const quickExit = !preload && !signal && code === 0 && durationMs < 2000;
      const entry = {
        at: this.status.startedAt,
        endedAt: this.status.endedAt,
        profileId,
        profileLabel: profile.label || profileId,
        exitCode: code,
        purpose: preload ? 'preload' : 'game',
        ok: !signal && code === 0,
        quickExit,
        durationMs,
        explanation: explanation ? { title: explanation.title, hex: explanation.hex } : null,
      };
      try {
        const config = this.store.get();
        if (preload) {
          config.lastPreload = entry;
          config.preloadHistory = [entry, ...(config.preloadHistory || [])].slice(0, 20);
        } else {
          config.history = [entry, ...(config.history || [])].slice(0, 40);
          config.lastLaunch = entry;
        }
        this.store.save(config).catch(() => {});
      } catch {
        /* ignore */
      }

      this.emit({ type: 'exit', status: this.getStatus(), entry, explanation });
    });

    this.emit({ type: 'status', status: this.getStatus() });
    return { ok: true, status: this.getStatus(), notes };
  }

  stop() {
    if (!this.proc) return { ok: false, error: 'No game session is running.' };
    const pid = this.proc.pid;
    this.status.stoppedByUser = true;
    this.record('info', 'Stop requested — terminating the process tree…');
    if (pid) {
      execFile('taskkill.exe', ['/PID', String(pid), '/T', '/F'], { windowsHide: true }, () => {});
    } else {
      try {
        this.proc.kill();
      } catch {
        /* ignore */
      }
    }
    this.emit({ type: 'status', status: this.getStatus() });
    return { ok: true, status: this.getStatus() };
  }
}

module.exports = { Launcher };
