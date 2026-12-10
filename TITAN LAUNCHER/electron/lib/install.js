'use strict';

const fs = require('fs');
const fsp = require('fs/promises');
const path = require('path');
const { spawn } = require('child_process');
const {
  run,
  runPowerShell,
  exists,
  statSafe,
  dirSize,
  isInside,
  writeAtomic,
  timestampName,
  safeName,
} = require('./util');

const GAME_EXE = 'game_scarlett_master.exe';
const TTD_EXPECTED = 34_411_776;

function normalizeRoot(input) {
  if (!input || typeof input !== 'string') return null;
  const raw = input.replace(/^"|"$/g, '').trim();
  if (!raw) return null;
  const candidates = [];
  const add = (value) => {
    if (!value) return;
    const resolved = path.resolve(value);
    if (!candidates.includes(resolved)) candidates.push(resolved);
  };

  if (/larp\.exe$/i.test(raw)) {
    add(path.dirname(path.dirname(raw)));
    add(path.dirname(raw));
  }
  add(raw);
  add(path.join(raw, 'Larp'));
  add(path.join(raw, 'larp'));
  add(path.join(raw, '..', 'Larp'));

  for (const candidate of candidates) {
    if (exists(path.join(candidate, 'bin', 'larp.exe'))) return candidate;
  }

  // one level deeper: <picked>\<some folder>\bin\larp.exe
  for (const candidate of candidates.slice(0, 2)) {
    let entries = [];
    try {
      entries = fs.readdirSync(candidate, { withFileTypes: true });
    } catch {
      continue;
    }
    for (const entry of entries) {
      if (!entry.isDirectory()) continue;
      const child = path.join(candidate, entry.name);
      if (exists(path.join(child, 'bin', 'larp.exe'))) return child;
      if (exists(path.join(child, 'larp.exe'))) return path.dirname(child);
    }
  }
  return null;
}

function detectGameRoot(input) {
  if (!input || typeof input !== 'string') return null;
  const raw = path.resolve(input.replace(/^"|"$/g, '').trim());
  if (!exists(raw)) return null;
  if (exists(path.join(raw, GAME_EXE))) return raw;

  const queue = [{ dir: raw, depth: 0 }];
  const limit = 3;
  while (queue.length) {
    const { dir, depth } = queue.shift();
    let entries = [];
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      continue;
    }
    for (const entry of entries) {
      if (!entry.isDirectory()) continue;
      const child = path.join(dir, entry.name);
      if (exists(path.join(child, GAME_EXE))) return child;
      if (depth < limit) queue.push({ dir: child, depth: depth + 1 });
    }
  }
  return null;
}

function fileInfo(p) {
  const st = statSafe(p);
  return st
    ? {
        path: p,
        exists: true,
        size: st.size,
        modified: st.mtime.toISOString(),
      }
    : { path: p, exists: false, size: 0, modified: null };
}

function readLaunchOptions(root) {
  const file = path.join(root, 'options.ini');
  const opt = {
    frame_rate: '60',
    stream_budget: 'default',
    wave_lanes: 'default',
    darner_mouse: 'off',
    fsr_fg_version: 'default',
    gpu_debug: 'off',
    mesh_counts: 'default',
    heap_first_lane: 'default',
    audio_gain: 'default',
    audio_reverb: 'on',
    byte_views: 'default',
    shader_replace: 'on',
  };
  const ignored = [];
  if (!exists(file)) return { ok: true, file, ...opt, ignored };
  let text;
  try {
    text = fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, '');
  } catch (error) {
    return { ok: false, error: `Could not read ${file}: ${error.message}` };
  }
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.replace(/[;#].*$/, '').trim();
    if (!line) continue;
    const eq = line.indexOf('=');
    if (eq < 0) {
      ignored.push(line);
      continue;
    }
    const key = line.slice(0, eq).trim().toLowerCase();
    const value = line.slice(eq + 1).trim().toLowerCase();
    if (!(key in opt)) {
      ignored.push(key);
      continue;
    }
    opt[key] = value;
  }
  if (!['30', '40', '60'].includes(opt.frame_rate)) {
    return { ok: false, error: `options.ini: frame_rate is 30, 40 or 60, not ${opt.frame_rate}` };
  }
  if (!/^(default|[1-9][0-9]{0,6})$/.test(opt.stream_budget)) {
    return { ok: false, error: `options.ini: stream_budget is default or a number of MB, not ${opt.stream_budget}` };
  }
  if (!['default', '32', '64'].includes(opt.wave_lanes)) {
    return { ok: false, error: `options.ini: wave_lanes is default, 32 or 64, not ${opt.wave_lanes}` };
  }
  if (!['off', 'on'].includes(opt.darner_mouse)) {
    return { ok: false, error: `options.ini: darner_mouse is off or on, not ${opt.darner_mouse}` };
  }
  if (!['default', '3.1', '4.0'].includes(opt.fsr_fg_version)) {
    return { ok: false, error: `options.ini: fsr_fg_version is default, 3.1 or 4.0, not ${opt.fsr_fg_version}` };
  }
  if (!['off', 'on'].includes(opt.gpu_debug)) {
    return { ok: false, error: `options.ini: gpu_debug is off or on, not ${opt.gpu_debug}` };
  }
  if (!['default', 'exact'].includes(opt.mesh_counts)) {
    return { ok: false, error: `options.ini: mesh_counts is default or exact, not ${opt.mesh_counts}` };
  }
  if (!['default', 'on', 'off'].includes(opt.heap_first_lane)) {
    return { ok: false, error: `options.ini: heap_first_lane is default, on or off, not ${opt.heap_first_lane}` };
  }
  if (!/^(default|[0-4](\.[0-9]+)?)$/.test(opt.audio_gain)) {
    return { ok: false, error: `options.ini: audio_gain is default or a number from 0 to 4, not ${opt.audio_gain}` };
  }
  if (!['on', 'off'].includes(opt.audio_reverb)) {
    return { ok: false, error: `options.ini: audio_reverb is on or off, not ${opt.audio_reverb}` };
  }
  if (!['default', 'off'].includes(opt.byte_views)) {
    return { ok: false, error: `options.ini: byte_views is default or off, not ${opt.byte_views}` };
  }
  if (!['on', 'off'].includes(opt.shader_replace)) {
    return { ok: false, error: `options.ini: shader_replace is on or off, not ${opt.shader_replace}` };
  }
  return { ok: true, file, ...opt, ignored };
}

function readGameDir(root) {
  if (!root) return null;
  const file = path.join(root, 'game-dir.txt');
  if (!exists(file)) return { file, exists: false, path: null };
  try {
    const buf = fs.readFileSync(file);
    const text = buf[0] === 0xff && buf[1] === 0xfe
      ? buf.subarray(2).toString('utf16le')
      : buf.toString('utf8').replace(/^\uFEFF/, '');
    const line = text.split(/\r?\n/)[0].trim();
    return { file, exists: true, path: line || null };
  } catch {
    return { file, exists: true, path: null };
  }
}

async function writeGameDir(root, gameRoot) {
  if (!root) throw new Error('Launcher folder is not configured.');
  if (!gameRoot) throw new Error('Game folder is not configured.');
  const gameExe = path.join(gameRoot, GAME_EXE);
  if (!exists(gameExe)) throw new Error(`${GAME_EXE} was not found in the selected game folder.`);
  const file = path.join(root, 'game-dir.txt');
  await writeAtomic(file, `${path.resolve(gameRoot)}\r\n`);
  return { ok: true, file, gameRoot: path.resolve(gameRoot) };
}

function check(root, gameRoot) {
  const checks = [];
  const push = (item) => checks.push(item);

  const larpExe = root ? path.join(root, 'bin', 'larp.exe') : null;
  const exeInfo = larpExe ? fileInfo(larpExe) : { exists: false, size: 0, modified: null, path: null };
  const scripts = root
    ? {
        s: path.join(root, 'series-s.cmd'),
        x: path.join(root, 'series-x.cmd'),
        configure: path.join(root, 'configure.cmd'),
      }
    : { s: null, x: null, configure: null };

  const gameExePath = gameRoot ? path.join(gameRoot, GAME_EXE) : null;
  const gameExe = gameExePath ? fileInfo(gameExePath) : { exists: false, size: 0, modified: null, path: null };

  if (root) {
    push({
      id: 'launcher-root',
      label: 'Launcher folder',
      status: 'ok',
      detail: root,
      required: true,
    });
  } else {
    push({
      id: 'launcher-root',
      label: 'Launcher folder',
      status: 'fail',
      detail: 'Not found. Pick the folder that contains bin\\larp.exe.',
      fix: 'Extract the FULL larp release zip, then select the Larp folder.',
      required: true,
    });
  }

  if (exeInfo.exists) {
    const mb = exeInfo.size ? `${(exeInfo.size / 1024 / 1024).toFixed(1)} MB` : 'size unknown';
    push({
      id: 'larp-exe',
      label: 'larp.exe',
      status: 'ok',
      detail: `bin\\larp.exe · ${mb}`,
      required: true,
    });
  } else if (root) {
    push({
      id: 'larp-exe',
      label: 'larp.exe',
      status: 'fail',
      detail: 'Missing from the launcher bin folder.',
      fix: 'Place larp.exe in Larp\\bin\\ next to shader-replace, dlss and fsr.',
      required: true,
    });
  }

  if (gameRoot && gameExe.exists) {
    push({
      id: 'game-root',
      label: 'Game folder',
      status: 'ok',
      detail: gameRoot,
      required: true,
    });
  } else if (gameRoot) {
    push({
      id: 'game-root',
      label: 'Game folder',
      status: 'fail',
      detail: `${GAME_EXE} is missing from the selected folder.`,
      fix: 'Select the unpacked game folder that contains the .rpf packages.',
      required: true,
    });
  } else {
    push({
      id: 'game-root',
      label: 'Game folder',
      status: 'fail',
      detail: 'Not configured.',
      fix: 'Run configure.cmd or select the folder containing game_scarlett_master.exe.',
      required: true,
    });
  }

  const gameDir = readGameDir(root);
  if (root) {
    if (!gameDir.exists) {
      push({
        id: 'game-dir-txt',
        label: 'game-dir.txt',
        status: 'info',
        detail: 'Not present. Direct launch does not need it; the stock series-*.cmd / launch.ps1 does.',
        fix: 'Use Setup → Write game-dir.txt if you want to launch outside Titan Launcher.',
        required: false,
      });
    } else if (gameRoot && gameDir.path && path.resolve(gameDir.path).toLowerCase() !== path.resolve(gameRoot).toLowerCase()) {
      push({
        id: 'game-dir-txt',
        label: 'game-dir.txt',
        status: 'warn',
        detail: `Points to ${gameDir.path}, but the launcher uses ${gameRoot}.`,
        fix: 'Use Setup → Write game-dir.txt to sync it, or re-run configure.cmd.',
        required: false,
      });
    } else {
      push({
        id: 'game-dir-txt',
        label: 'game-dir.txt',
        status: 'ok',
        detail: gameDir.path || 'Present.',
        required: false,
      });
    }
  }

  if (root && exists(path.join(root, 'options.ini'))) {
    const opts = readLaunchOptions(root);
    if (opts.ok) {
      const extras = [
        opts.wave_lanes !== 'default' ? `wave_lanes=${opts.wave_lanes}` : '',
        opts.darner_mouse !== 'off' ? `darner_mouse=${opts.darner_mouse}` : '',
        opts.fsr_fg_version !== 'default' ? `fsr_fg_version=${opts.fsr_fg_version}` : '',
        opts.gpu_debug !== 'off' ? `gpu_debug=${opts.gpu_debug}` : '',
        opts.heap_first_lane !== 'default' ? `heap_first_lane=${opts.heap_first_lane}` : '',
      ].filter(Boolean);
      push({
        id: 'options-ini',
        label: 'options.ini',
        status: 'ok',
        detail: `frame_rate = ${opts.frame_rate}, stream_budget = ${opts.stream_budget}${extras.length ? ` · ${extras.join(', ')}` : ''}${opts.ignored?.length ? ` · ${opts.ignored.length} unknown key${opts.ignored.length === 1 ? '' : 's'} left intact` : ''}`,
        required: false,
      });
    } else {
      push({
        id: 'options-ini',
        label: 'options.ini',
        status: 'warn',
        detail: opts.error,
        fix: 'The stock launch script and direct mode only accept frame_rate = 30/40/60 and stream_budget = default or a number.',
        required: false,
      });
    }
  } else if (root) {
    push({
      id: 'options-ini',
      label: 'options.ini',
      status: 'info',
      detail: 'Not present — defaults are 60 FPS and stream_budget = default.',
      required: false,
    });
  }

  let rpf = { count: 0, bytes: 0, names: [] };
  let ttdb = { exists: false, size: 0, path: null };
  if (gameRoot && gameExe.exists) {
    try {
      const entries = fs.readdirSync(gameRoot, { withFileTypes: true });
      for (const entry of entries) {
        if (entry.isFile() && /\.rpf$/i.test(entry.name)) {
          rpf.count += 1;
          const st = statSafe(path.join(gameRoot, entry.name));
          if (st) rpf.bytes += st.size;
          if (rpf.names.length < 8) rpf.names.push(entry.name);
        }
      }
    } catch {
      /* ignore */
    }
    const ttdbPath = path.join(gameRoot, 'data', 'ttdb', 'graphics', 'ttdb_graphics.ttpf');
    const st = statSafe(ttdbPath);
    if (st) {
      ttdb = { exists: true, size: st.size, path: ttdbPath };
      push({
        id: 'ttdb',
        label: 'Texture database',
        status: st.size === TTD_EXPECTED ? 'ok' : 'warn',
        detail:
          st.size === TTD_EXPECTED
            ? `ttdb_graphics.ttpf · ${(st.size / 1024 / 1024).toFixed(1)} MB`
            : `Unexpected size ${st.size.toLocaleString()} bytes (expected ${TTD_EXPECTED.toLocaleString()}).`,
        fix: st.size === TTD_EXPECTED ? undefined : 'Some repacks omit the graphics subfolder or ship a truncated file.',
        required: false,
      });
    } else {
      push({
        id: 'ttdb',
        label: 'Texture database',
        status: 'warn',
        detail: 'data\\ttdb\\graphics\\ttdb_graphics.ttpf not found.',
        fix: 'Verify the game dump is complete — this file is required for the title screen.',
        required: false,
      });
    }
  }

  if (rpf.count > 0) {
    push({
      id: 'rpf',
      label: 'Game packages',
      status: 'ok',
      detail: `${rpf.count} .rpf package${rpf.count === 1 ? '' : 's'} · ${(rpf.bytes / 1024 ** 3).toFixed(1)} GB`,
      required: false,
    });
  } else if (gameExe.exists) {
    push({
      id: 'rpf',
      label: 'Game packages',
      status: 'warn',
      detail: 'No .rpf files next to the game executable.',
      fix: 'Point the launcher at the folder that holds both the executable and the .rpf packages.',
      required: false,
    });
  }

  const scriptsFound = [scripts.s, scripts.x].filter((p) => p && exists(p));
  if (scriptsFound.length === 2) {
    push({
      id: 'scripts',
      label: 'Launch scripts',
      status: 'ok',
      detail: 'series-s.cmd and series-x.cmd found.',
      required: false,
    });
  } else if (root) {
    push({
      id: 'scripts',
      label: 'Launch scripts',
      status: 'warn',
      detail: scriptsFound.length ? 'Only one of series-s.cmd / series-x.cmd is present.' : 'Launch scripts are missing.',
      fix: 'Re-extract the FULL release zip, or launch larp.exe directly from Settings → Launch profile.',
      required: false,
    });
  }

  const runtimeDirs = root
    ? [
        ['bin\\dlss', path.join(root, 'bin', 'dlss')],
        ['bin\\fsr', path.join(root, 'bin', 'fsr')],
        ['bin\\D3D12', path.join(root, 'bin', 'D3D12')],
        ['bin\\shader-replace', path.join(root, 'bin', 'shader-replace')],
      ]
    : [];
  const presentDirs = runtimeDirs.filter(([, p]) => exists(p));
  if (root) {
    push({
      id: 'runtime',
      label: 'Runtime modules',
      status: presentDirs.length === runtimeDirs.length ? 'ok' : presentDirs.length ? 'warn' : 'warn',
      detail:
        presentDirs.length === runtimeDirs.length
          ? 'DLSS, FSR, D3D12 and shader-replace are all present.'
          : `Found ${presentDirs.length}/${runtimeDirs.length}: ${runtimeDirs
              .filter(([, p]) => !exists(p))
              .map(([n]) => n)
              .join(', ')} missing.`,
      fix: 'larp.exe must sit next to shader-replace, dlss and fsr. Re-extract the FULL package.',
      required: false,
    });
  }

  const cacheDir = root ? path.join(root, 'cache') : null;
  const cacheExists = cacheDir && exists(cacheDir);
  if (root) {
    push({
      id: 'cache',
      label: 'Shader cache',
      status: 'info',
      detail: cacheExists ? 'Cache folder present — clear it after updating larp.exe.' : 'No cache yet — it is created on first launch.',
      required: false,
    });
  }

  const controls = root ? path.join(root, 'controls.ini') : null;
  if (root) {
    push({
      id: 'controls',
      label: 'controls.ini',
      status: controls && exists(controls) ? 'ok' : 'info',
      detail: controls && exists(controls) ? 'Custom input bindings detected.' : 'Optional — use the controls editor in Tools to create one.',
      required: false,
    });
  }

  let mods = [];
  if (root) {
    const modsDir = path.join(root, 'mods');
    try {
      mods = fs.readdirSync(modsDir).filter((name) => /\.(dll|asi)$/i.test(name));
    } catch {
      mods = [];
    }
    push({
      id: 'mods',
      label: 'Mods loader',
      status: mods.length ? 'ok' : 'info',
      detail: mods.length ? `${mods.length} mod${mods.length === 1 ? '' : 's'} enabled.` : 'mods\\ folder is empty.',
      required: false,
    });
  }

  const required = checks.filter((c) => c.required);
  const passed = required.filter((c) => c.status === 'ok').length;
  const warnings = checks.filter((c) => c.status === 'warn').length;
  const failures = checks.filter((c) => c.status === 'fail').length;

  const structure = {
    bin: !!(root && exists(path.join(root, 'bin'))),
    cache: !!(root && exists(path.join(root, 'cache'))),
    logs: !!(root && exists(path.join(root, 'logs'))),
    mods: !!(root && exists(path.join(root, 'mods'))),
    dlss: !!(root && exists(path.join(root, 'bin', 'dlss'))),
    fsr: !!(root && exists(path.join(root, 'bin', 'fsr'))),
    d3d12: !!(root && exists(path.join(root, 'bin', 'D3D12'))),
    shaderReplace: !!(root && exists(path.join(root, 'bin', 'shader-replace'))),
    optionsIni: !!(root && exists(path.join(root, 'options.ini'))),
    settingsIni: !!(root && exists(path.join(root, 'settings.ini'))),
    controlsIni: !!(root && exists(path.join(root, 'controls.ini'))),
    gameDirTxt: !!(root && exists(path.join(root, 'game-dir.txt'))),
  };

  return {
    ok: !!(root && exeInfo.exists && gameRoot && gameExe.exists),
    ready: required.length > 0 && passed === required.length,
    score: required.length ? Math.round((passed / required.length) * 100) : 0,
    checks,
    requiredTotal: required.length,
    requiredPassed: passed,
    warnings,
    failures,
    paths: {
      root: root || null,
      gameRoot: gameRoot || null,
      exe: exeInfo.exists ? larpExe : null,
      scripts,
      cache: cacheDir,
      logs: root ? path.join(root, 'logs') : null,
      data: root ? path.join(root, 'data', '7952987A') : null,
      gameDir,
    },
    game: {
      exe: gameExe,
      rpf,
      ttdb,
      rpfNames: rpf.names,
    },
    structure,
    mods,
    validatedAt: new Date().toISOString(),
  };
}

function listIni(root) {
  if (!root || !exists(root)) return [];
  const results = [];
  const queue = [{ dir: root, depth: 0 }];
  while (queue.length && results.length < 80) {
    const { dir, depth } = queue.shift();
    let entries = [];
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      continue;
    }
    for (const entry of entries) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        if (depth < 1 && !['cache', 'logs', 'data', 'mods', 'mods-disabled'].includes(entry.name.toLowerCase())) {
          queue.push({ dir: full, depth: depth + 1 });
        }
      } else if (entry.isFile() && /\.(ini|cfg|txt)$/i.test(entry.name)) {
        const st = statSafe(full);
        if (!st || st.size > 2 * 1024 * 1024) continue;
        results.push({
          name: path.relative(root, full),
          path: full,
          size: st.size,
          modified: st.mtime.toISOString(),
        });
      }
    }
  }
  return results.sort((a, b) => {
    const aTop = a.name.includes(path.sep) ? 1 : 0;
    const bTop = b.name.includes(path.sep) ? 1 : 0;
    return aTop - bTop || a.name.localeCompare(b.name);
  });
}

function readTextFile(file, root, maxBytes = 2_000_000) {
  if (!file || !root || !isInside(root, file)) throw new Error('File is outside the launcher folder.');
  const st = statSafe(file);
  if (!st || !st.isFile()) throw new Error('File not found.');
  if (st.size > maxBytes) throw new Error('File is too large to open here.');
  return fs.readFileSync(file, 'utf8');
}

const iniBackupDir = (backupDir) => path.join(backupDir, 'ini');

async function writeTextFile(file, text, root, backupDir) {
  if (!file || !root || !isInside(root, file)) throw new Error('File is outside the launcher folder.');
  if (typeof text !== 'string') throw new Error('Invalid file contents.');
  if (Buffer.byteLength(text, 'utf8') > 2_000_000) throw new Error('File is too large.');

  let backup = null;
  if (exists(file)) {
    const dir = iniBackupDir(backupDir);
    await fsp.mkdir(dir, { recursive: true });
    const rel = path.relative(root, file).replace(/[\\/]+/g, '_');
    backup = path.join(dir, `${safeName(rel)}.${timestampName()}.bak`);
    await fsp.copyFile(file, backup);
  }
  await writeAtomic(file, text);
  return { ok: true, backup };
}

function patchIniText(text, updates) {
  const eol = /\r\n/.test(text) ? '\r\n' : '\n';
  const lines = String(text).split(/\r?\n/);
  const pending = new Map(Object.entries(updates).map(([k, v]) => [k.toLowerCase(), { key: k, value: v }]));

  for (let i = 0; i < lines.length; i += 1) {
    const match = lines[i].match(/^(\s*)([A-Za-z0-9_.-]+)(\s*=\s*)(.*)$/);
    if (!match) continue;
    const lower = match[2].toLowerCase();
    const entry = pending.get(lower);
    if (!entry) continue;
    lines[i] = `${match[1]}${match[2]}${match[3]}${entry.value}`;
    pending.delete(lower);
  }
  if (pending.size) {
    if (lines.length && lines[lines.length - 1].trim() !== '') lines.push('');
    for (const { key, value } of pending.values()) lines.push(`${key} = ${value}`);
  }
  return lines.join(eol);
}

async function applyProfileIni(root, profile, backupDir) {
  const results = [];
  if (!root || !profile) return results;
  const plan = [];
  if (profile.ini?.stream_budget) plan.push({ file: 'options.ini', key: 'stream_budget', value: profile.ini.stream_budget });
  if (profile.ini?.frame_rate) plan.push({ file: 'options.ini', key: 'frame_rate', value: profile.ini.frame_rate });
  if (profile.ini?.resolution) plan.push({ file: 'settings.ini', key: 'resolution', value: profile.ini.resolution });

  for (const item of plan) {
    const file = path.join(root, item.file);
    if (!exists(file)) {
      results.push({ ...item, applied: false, reason: `${item.file} not found` });
      continue;
    }
    try {
      const text = fs.readFileSync(file, 'utf8');
      const next = patchIniText(text, { [item.key]: item.value });
      if (next !== text) await writeTextFile(file, next, root, backupDir);
      results.push({ ...item, applied: true });
    } catch (error) {
      results.push({ ...item, applied: false, reason: error.message });
    }
  }
  return results;
}

function cacheStats(root) {
  if (!root) return { exists: false, bytes: 0, files: 0, dirs: 0 };
  const dir = path.join(root, 'cache');
  if (!exists(dir)) return { exists: false, path: dir, bytes: 0, files: 0, dirs: 0 };
  return { exists: true, path: dir, ...dirSize(dir) };
}

async function clearCache(root) {
  if (!root) throw new Error('Launcher folder is not configured.');
  const dir = path.join(root, 'cache');
  if (!exists(dir)) return { ok: true, removed: false };
  const before = dirSize(dir);
  await fsp.rm(dir, { recursive: true, force: true });
  return { ok: true, removed: true, ...before };
}

function listLogs(root) {
  if (!root || !exists(root)) return [];
  const results = [];
  const add = (dir, pattern, label) => {
    let entries = [];
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return;
    }
    for (const entry of entries) {
      if (!entry.isFile() || !pattern.test(entry.name)) continue;
      const full = path.join(dir, entry.name);
      const st = statSafe(full);
      if (!st) continue;
      results.push({
        name: label ? path.join(label, entry.name) : entry.name,
        path: full,
        size: st.size,
        modified: st.mtime.toISOString(),
      });
    }
  };
  add(path.join(root, 'logs'), /\.(log|txt|zip)$/i, 'logs');
  add(root, /^(crashes\.log|.*\.log)$/i, '');
  return results.sort((a, b) => new Date(b.modified) - new Date(a.modified));
}

function readLog(root, file, maxBytes = 240_000) {
  if (!file || !root || !isInside(root, file)) throw new Error('Log file is outside the launcher folder.');
  const st = statSafe(file);
  if (!st || !st.isFile()) throw new Error('Log file not found.');
  const length = Math.min(st.size, maxBytes);
  const start = Math.max(0, st.size - length);
  const fd = fs.openSync(file, 'r');
  try {
    const buffer = Buffer.alloc(length);
    fs.readSync(fd, buffer, 0, length, start);
    return {
      ok: true,
      text: buffer.toString('utf8'),
      truncated: st.size > maxBytes,
      size: st.size,
      modified: st.mtime.toISOString(),
    };
  } finally {
    fs.closeSync(fd);
  }
}

async function nvProfile(root, mb) {
  if (!root) throw new Error('Launcher folder is not configured.');
  const exe = path.join(root, 'bin', 'larp.exe');
  if (!exists(exe)) throw new Error('bin\\larp.exe was not found.');
  const value = String(Number(mb) === 1024 ? 1024 : 2048);
  const result = await run(exe, ['nv-profile', '--mb', value], { cwd: root, timeout: 90_000 });
  const output = `${result.stdout}\n${result.stderr}`.trim();
  const needsAdmin = /access is denied|requires administrator|elevat|admin/i.test(output);
  return {
    ok: result.ok,
    mb: Number(value),
    code: result.code,
    output: output || (result.ok ? 'Shader heap updated.' : 'The command did not return any output.'),
    needsAdmin,
  };
}

async function zipLogs(root) {
  if (!root) throw new Error('Launcher folder is not configured.');
  const exe = path.join(root, 'bin', 'larp.exe');
  if (!exists(exe)) throw new Error('bin\\larp.exe was not found.');
  const result = await run(exe, ['zip-logs'], { cwd: root, timeout: 180_000 });
  const logs = listLogs(root).filter((entry) => /\.zip$/i.test(entry.name));
  return {
    ok: result.ok,
    code: result.code,
    output: `${result.stdout}\n${result.stderr}`.trim(),
    archive: logs[0] || null,
    logs,
  };
}

function modsState(root) {
  if (!root) return { enabled: [], disabled: [] };
  const read = (dir) => {
    if (!exists(dir)) return [];
    let entries = [];
    try {
      entries = fs.readdirSync(dir, { withFileTypes: true });
    } catch {
      return [];
    }
    return entries
      .filter((entry) => entry.isFile() && /\.(dll|asi)$/i.test(entry.name))
      .map((entry) => {
        const st = statSafe(path.join(dir, entry.name));
        return { name: entry.name, size: st ? st.size : 0, modified: st ? st.mtime.toISOString() : null };
      })
      .sort((a, b) => a.name.localeCompare(b.name));
  };
  return {
    enabled: read(path.join(root, 'mods')),
    disabled: read(path.join(root, 'mods-disabled')),
    modsDir: path.join(root, 'mods'),
    disabledDir: path.join(root, 'mods-disabled'),
  };
}

async function toggleMod(root, name, enabled) {
  if (!root) throw new Error('Launcher folder is not configured.');
  if (!/^[^\\/:*?"<>|]+\.(dll|asi)$/i.test(String(name))) throw new Error('Invalid mod name.');
  const from = path.join(root, enabled ? 'mods-disabled' : 'mods', name);
  const toDir = path.join(root, enabled ? 'mods' : 'mods-disabled');
  const to = path.join(toDir, name);
  if (!exists(from)) throw new Error('Mod file not found.');
  await fsp.mkdir(toDir, { recursive: true });
  await fsp.rename(from, to);
  return modsState(root);
}

function findSaveData(root, gameRoot) {
  const candidates = [];
  if (root) candidates.push(path.join(root, 'data', '7952987A'), path.join(root, 'data'));
  if (gameRoot) candidates.push(path.join(gameRoot, 'data', '7952987A'), path.join(gameRoot, 'data'));
  for (const dir of candidates) {
    if (!dir) continue;
    if (exists(path.join(dir, 'saves')) || exists(path.join(dir, 'storage'))) {
      return dir;
    }
  }
  return root ? path.join(root, 'data', '7952987A') : null;
}

function quotePs(value) {
  return `'${String(value).replace(/'/g, "''")}'`;
}

async function createBackup(root, gameRoot, backupDir) {
  if (!root) throw new Error('Launcher folder is not configured.');
  const source = findSaveData(root, gameRoot);
  if (!source) throw new Error('No save data folder found.');
  const items = ['saves', 'storage'].filter((name) => exists(path.join(source, name)));
  if (!items.length) throw new Error(`Neither saves nor storage exist in ${source}.`);

  await fsp.mkdir(backupDir, { recursive: true });
  const base = `TitanSaves_${timestampName()}`;
  let file = path.join(backupDir, `${base}.zip`);
  let counter = 1;
  while (exists(file)) {
    file = path.join(backupDir, `${base}-${counter}.zip`);
    counter += 1;
  }

  const tar = await run('tar.exe', ['-a', '-c', '-f', file, '-C', source, ...items], { timeout: 180_000 });
  if (!tar.ok || !exists(file)) {
    const list = items.map((name) => quotePs(path.join(source, name))).join(',');
    const script = `Compress-Archive -LiteralPath @(${list}) -DestinationPath ${quotePs(file)} -Force`;
    const ps = await runPowerShell(script, { timeout: 180_000 });
    if (!ps.ok || !exists(file)) {
      throw new Error(ps.stderr || tar.stderr || 'Could not create the save archive.');
    }
  }

  const st = statSafe(file);
  return {
    ok: true,
    file,
    name: path.basename(file),
    bytes: st ? st.size : 0,
    created: new Date().toISOString(),
    source,
    items,
  };
}

async function listBackups(backupDir) {
  await fsp.mkdir(backupDir, { recursive: true });
  let entries = [];
  try {
    entries = fs.readdirSync(backupDir, { withFileTypes: true });
  } catch {
    return [];
  }
  return entries
    .filter((entry) => entry.isFile() && /\.zip$/i.test(entry.name))
    .map((entry) => {
      const full = path.join(backupDir, entry.name);
      const st = statSafe(full);
      return {
        name: entry.name,
        path: full,
        size: st ? st.size : 0,
        modified: st ? st.mtime.toISOString() : null,
      };
    })
    .sort((a, b) => new Date(b.modified) - new Date(a.modified));
}

async function restoreBackup(root, gameRoot, backupDir, file) {
  if (!root) throw new Error('Launcher folder is not configured.');
  if (!file || !isInside(backupDir, file)) throw new Error('Backup is outside the backup folder.');
  if (!exists(file)) throw new Error('Backup archive not found.');
  const target = findSaveData(root, gameRoot);
  if (!target) throw new Error('Could not locate the save data folder.');

  let safety = null;
  try {
    safety = await createBackup(root, gameRoot, backupDir);
  } catch {
    /* a safety backup is best-effort */
  }

  await fsp.mkdir(target, { recursive: true });
  const tar = await run('tar.exe', ['-x', '-f', file, '-C', target], { timeout: 300_000 });
  if (!tar.ok) {
    const script = `Expand-Archive -LiteralPath ${quotePs(file)} -DestinationPath ${quotePs(target)} -Force`;
    const ps = await runPowerShell(script, { timeout: 300_000 });
    if (!ps.ok) throw new Error(ps.stderr || tar.stderr || 'Could not restore the archive.');
  }
  return { ok: true, target, safety: safety ? safety.file : null };
}

async function deleteBackup(backupDir, file) {
  if (!file || !isInside(backupDir, file)) throw new Error('Backup is outside the backup folder.');
  if (!exists(file)) return { ok: true };
  await fsp.rm(file, { force: true });
  return { ok: true };
}

function runConfigure(root) {
  if (!root) throw new Error('Launcher folder is not configured.');
  const script = path.join(root, 'configure.cmd');
  if (!exists(script)) throw new Error('configure.cmd was not found.');
  const child = spawn('cmd.exe', ['/d', '/s', '/c', 'start "" cmd /k configure.cmd'], {
    cwd: root,
    detached: true,
    stdio: 'ignore',
  });
  child.unref();
  return { ok: true };
}

const EXIT_CODES = [
  {
    code: -2005270523,
    hex: '0x887A0005',
    title: 'GPU device removed (DXGI_ERROR_DEVICE_REMOVED)',
    causes: [
      'The GPU driver reset while larp.exe was submitting work.',
      'Shader heap is too small on NVIDIA, or VRAM ran out with a large stream budget.',
    ],
    fixes: [
      'NVIDIA: run the shader heap tool at 2048 MB (or 1024 MB on 8 GB cards) from an elevated shell.',
      'Use the Series S profile and set stream_budget to 2500 in options.ini.',
      'Close overlays, browser hardware acceleration and other GPU-heavy apps, then retry.',
    ],
  },
  {
    code: -1073741819,
    hex: '0xC0000005',
    title: 'Access violation (AMD shader compiler crash)',
    causes: [
      'The AMD amdxc64 shader compiler crashed on broken cached DXIL.',
      'larp.exe is older than v2 on an RX 9000-series card.',
    ],
    fixes: [
      'Update bin\\larp.exe to the latest release.',
      'Delete the entire Larp\\cache folder before launching so DXIL is rebuilt.',
      'If it persists, enable LARP_LEAVE_OUT for the reported shader hash.',
    ],
  },
  {
    code: -1073740791,
    hex: '0xC0000409',
    title: 'WaterTarget: no host copy',
    causes: ['The wrong GPU was selected (laptop / integrated graphics), or VRAM was exhausted.'],
    fixes: [
      'Windows Settings → System → Display → Graphics: add bin\\larp.exe and set High Performance.',
      'Launch the Series S profile and lower stream_budget to 2000.',
      'Close other applications using the GPU.',
    ],
  },
  {
    code: -2147483645,
    hex: '0x80000003',
    title: 'Debug break / assert',
    causes: [
      'Missing texture database (ttdb_graphics.ttpf) — check the offset in crashes.log (+0x3e42541).',
      'Custom output resolution assert at System Init, Frame 0 (+0x247af2d) on older builds.',
    ],
    fixes: [
      'Verify <game>\\data\\ttdb\\graphics\\ttdb_graphics.ttpf exists and is 34,411,776 bytes.',
      'Update larp.exe to v4+ for 1440p/1080p/936p/720p support, or remove resolution= from settings.ini.',
    ],
  },
  {
    code: -1073741515,
    hex: '0xC0000135',
    title: 'A required DLL was not found',
    causes: ['larp.exe was copied outside the full Larp\\bin package.'],
    fixes: ['Keep larp.exe next to shader-replace, dlss, fsr and D3D12 in Larp\\bin.'],
  },
  {
    code: 0,
    hex: '0x0',
    title: 'Clean exit',
    causes: ['The game closed normally or the wrapper exited without an error.'],
    fixes: ['Nothing to fix. If the game closed too early, check logs\\ and crashes.log.'],
  },
  {
    code: 1,
    hex: '0x1',
    title: 'Generic failure',
    causes: ['The launch script or larp.exe returned a non-zero status without a mapped code.'],
    fixes: [
      'Open the launcher log and the newest file in Larp\\logs.',
      'Run the log packager (larp zip-logs) and attach the archive to a bug report.',
    ],
  },
];

function normalizeExitCode(code) {
  const n = Number(code);
  if (!Number.isFinite(n)) return null;
  return n > 0x7fffffff ? n - 0x100000000 : Math.trunc(n);
}

function explainExit(code) {
  const normalized = normalizeExitCode(code);
  if (normalized === null) return null;
  const known = EXIT_CODES.find((item) => item.code === normalized);
  if (known) return { ...known, code: normalized, raw: Number(code) };
  return {
    code: normalized,
    raw: Number(code),
    hex: `0x${(normalized >>> 0).toString(16).toUpperCase()}`,
    title: 'Unknown exit code',
    causes: ['The launcher does not recognise this status.'],
    fixes: ['Run the log packager and attach the archive to a GitHub issue.'],
  };
}

module.exports = {
  GAME_EXE,
  TTD_EXPECTED,
  normalizeRoot,
  detectGameRoot,
  readGameDir,
  writeGameDir,
  readLaunchOptions,
  check,
  listIni,
  readTextFile,
  writeTextFile,
  patchIniText,
  applyProfileIni,
  cacheStats,
  clearCache,
  listLogs,
  readLog,
  nvProfile,
  zipLogs,
  modsState,
  toggleMod,
  findSaveData,
  createBackup,
  listBackups,
  restoreBackup,
  deleteBackup,
  runConfigure,
  EXIT_CODES,
  explainExit,
  normalizeExitCode,
};
