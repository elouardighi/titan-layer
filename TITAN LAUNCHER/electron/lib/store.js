'use strict';

const fs = require('fs');
const path = require('path');
const { writeAtomic } = require('./util');

const PROFILE_DEFAULTS = {
  'series-s': {
    label: 'Series S',
    blurb: '8–12 GB VRAM · conservative streaming budgets',
    mode: 'direct',
    script: 'series-s.cmd',
    args: [],
    env: {},
    ini: { resolution: '', stream_budget: '', frame_rate: '' },
  },
  'series-x': {
    label: 'Series X',
    blurb: '16 GB+ VRAM · full quality budgets',
    mode: 'direct',
    script: 'series-x.cmd',
    args: [],
    env: {},
    ini: { resolution: '', stream_budget: '', frame_rate: '' },
  },
  custom: {
    label: 'Custom',
    blurb: 'Advanced profile · direct larp.exe launch',
    mode: 'direct',
    script: 'series-x.cmd',
    args: [],
    env: {},
    ini: { resolution: '', stream_budget: '', frame_rate: '' },
  },
};

function defaults() {
  return {
    version: 2,
    launcherRoot: null,
    gameRoot: null,
    activeProfile: 'series-x',
    profiles: JSON.parse(JSON.stringify(PROFILE_DEFAULTS)),
    prefs: {
      accent: 'gold',
      reduceMotion: false,
      confirmDangerous: true,
      patchIni: true,
      autoValidate: true,
      autoCheckUpdates: true,
      closeToTray: false,
      preloadBeforeLaunch: false,
      preloadFlushSeconds: 10,
      startPage: 'overview',
      defaultProfile: 'series-x',
      showAdvanced: true,
      window: { width: 1460, height: 940, x: null, y: null, maximized: false },
    },
    history: [],
    lastLaunch: null,
    lastPreload: null,
    preloadHistory: [],
    createdAt: new Date().toISOString(),
  };
}

function isPlainObject(value) {
  return !!value && typeof value === 'object' && !Array.isArray(value);
}

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function mergeDefaults(target, source) {
  if (!isPlainObject(source)) return target;
  for (const key of Object.keys(source)) {
    if (key === '__proto__' || key === 'constructor' || key === 'prototype') continue;
    const value = source[key];
    if (isPlainObject(value) && isPlainObject(target[key])) {
      mergeDefaults(target[key], value);
    } else if (value !== undefined) {
      target[key] = clone(value);
    }
  }
  return target;
}

function sanitizeEnv(env) {
  const out = {};
  const reserved = new Set(['LARP_PRELOAD', 'LARP_PRELOAD_FLUSH_S']);
  if (!isPlainObject(env)) return out;
  for (const [key, value] of Object.entries(env)) {
    if (reserved.has(key)) continue;
    if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(key)) continue;
    if (value === null || value === undefined) continue;
    const text = String(value);
    if (text.length > 4096) continue;
    out[key] = text;
  }
  return out;
}

function sanitizePreload(input) {
  if (!isPlainObject(input)) return null;
  return {
    at: typeof input.at === 'string' ? input.at : null,
    endedAt: typeof input.endedAt === 'string' ? input.endedAt : null,
    profileId: typeof input.profileId === 'string' ? input.profileId.slice(0, 32) : '',
    exitCode: Number.isFinite(Number(input.exitCode)) ? Number(input.exitCode) : null,
    durationMs: Math.max(0, Number(input.durationMs) || 0),
    ok: !!input.ok,
  };
}

function sanitizeConfig(input) {
  const originalVersion = isPlainObject(input) && Number.isFinite(Number(input.version)) ? Number(input.version) : 0;
  const clean = defaults();
  mergeDefaults(clean, input);

  clean.launcherRoot = typeof clean.launcherRoot === 'string' && clean.launcherRoot.trim() ? clean.launcherRoot.trim() : null;
  clean.gameRoot = typeof clean.gameRoot === 'string' && clean.gameRoot.trim() ? clean.gameRoot.trim() : null;

  for (const [id, profile] of Object.entries(clean.profiles || {})) {
    if (!isPlainObject(profile)) {
      delete clean.profiles[id];
      continue;
    }
    profile.env = sanitizeEnv(profile.env);
    profile.ini = isPlainObject(profile.ini) ? profile.ini : { resolution: '', stream_budget: '', frame_rate: '' };
    profile.ini.resolution = typeof profile.ini.resolution === 'string' ? profile.ini.resolution.slice(0, 32) : '';
    profile.ini.stream_budget = typeof profile.ini.stream_budget === 'string' ? profile.ini.stream_budget.slice(0, 32) : '';
    profile.ini.frame_rate = typeof profile.ini.frame_rate === 'string' ? profile.ini.frame_rate.slice(0, 8) : '';
    profile.args = Array.isArray(profile.args) ? profile.args.map((a) => String(a).slice(0, 500)).slice(0, 64) : [];
    profile.mode = profile.mode === 'direct' ? 'direct' : 'script';
    profile.script = typeof profile.script === 'string' ? profile.script : 'series-x.cmd';
    profile.label = typeof profile.label === 'string' ? profile.label.slice(0, 40) : id;
    profile.blurb = typeof profile.blurb === 'string' ? profile.blurb.slice(0, 120) : '';
  }

  // v1 shipped with script launch as the default. The stock series-*.cmd clears every
  // inherited LARP_* variable, so launcher settings and preload never reached the game.
  // Migrate existing configs to the direct launcher (new installs already default to it).
  if (originalVersion < 2) {
    for (const profile of Object.values(clean.profiles || {})) {
      if (isPlainObject(profile)) profile.mode = 'direct';
    }
  }

  if (!clean.profiles[clean.activeProfile]) clean.activeProfile = 'series-x';
  if (!clean.profiles[clean.prefs.defaultProfile]) clean.prefs.defaultProfile = clean.activeProfile;

  clean.history = Array.isArray(clean.history) ? clean.history.slice(0, 40) : [];
  clean.lastPreload = sanitizePreload(clean.lastPreload);
  clean.preloadHistory = Array.isArray(clean.preloadHistory)
    ? clean.preloadHistory.map(sanitizePreload).filter(Boolean).slice(0, 20)
    : [];
  clean.prefs.preloadBeforeLaunch = !!clean.prefs.preloadBeforeLaunch;
  const flush = Number(clean.prefs.preloadFlushSeconds);
  clean.prefs.preloadFlushSeconds = Number.isFinite(flush) ? Math.min(120, Math.max(1, Math.round(flush))) : 10;
  clean.prefs.accent = ['gold', 'cyan', 'violet', 'emerald', 'rose'].includes(clean.prefs.accent)
    ? clean.prefs.accent
    : 'gold';
  clean.prefs.startPage = ['overview', 'setup', 'performance', 'input', 'tools', 'logs', 'settings'].includes(
    clean.prefs.startPage,
  )
    ? clean.prefs.startPage
    : 'overview';
  const win = clean.prefs.window || {};
  clean.prefs.window = {
    width: Math.min(2400, Math.max(1100, Number(win.width) || 1460)),
    height: Math.min(1600, Math.max(720, Number(win.height) || 940)),
    x: Number.isFinite(Number(win.x)) && win.x !== null ? Number(win.x) : null,
    y: Number.isFinite(Number(win.y)) && win.y !== null ? Number(win.y) : null,
    maximized: !!win.maximized,
  };
  clean.version = 2;
  return clean;
}

class Store {
  constructor(userDataDir) {
    this.dir = userDataDir;
    this.file = path.join(userDataDir, 'config.json');
    this.backupFile = path.join(userDataDir, 'config.backup.json');
    this.data = this.load();
  }

  load() {
    try {
      if (fs.existsSync(this.file)) {
        const raw = fs.readFileSync(this.file, 'utf8').replace(/^\uFEFF/, '');
        return sanitizeConfig(JSON.parse(raw));
      }
    } catch (error) {
      try {
        if (fs.existsSync(this.backupFile)) {
          return sanitizeConfig(JSON.parse(fs.readFileSync(this.backupFile, 'utf8').replace(/^\uFEFF/, '')));
        }
      } catch {
        /* ignore */
      }
    }
    return defaults();
  }

  get() {
    return this.data;
  }

  async save(next) {
    const sanitized = sanitizeConfig(next);
    sanitized.createdAt = this.data.createdAt || sanitized.createdAt;
    this.data = sanitized;
    try {
      if (fs.existsSync(this.file)) {
        await writeAtomic(this.backupFile, fs.readFileSync(this.file, 'utf8'));
      }
      await writeAtomic(this.file, JSON.stringify(sanitized, null, 2));
    } catch (error) {
      throw new Error(`Could not save launcher settings: ${error.message}`);
    }
    return this.data;
  }

  patch(partial) {
    const next = clone(this.data);
    mergeDefaults(next, partial);
    return this.save(next);
  }

  async reset() {
    const fresh = defaults();
    fresh.createdAt = this.data.createdAt;
    // keep discovered paths when resetting preferences only
    fresh.launcherRoot = this.data.launcherRoot;
    fresh.gameRoot = this.data.gameRoot;
    this.data = fresh;
    await writeAtomic(this.file, JSON.stringify(fresh, null, 2));
    return this.data;
  }
}

module.exports = { Store, defaults, sanitizeConfig };
