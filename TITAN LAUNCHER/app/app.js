import { icon, MARK } from './icons.js';

const api = window.titan;
const PAGE_IDS = ['overview', 'setup', 'performance', 'input', 'tools', 'logs', 'settings'];
const NAV_ICONS = {
  overview: 'home',
  setup: 'folder',
  performance: 'gauge',
  input: 'gamepad',
  tools: 'wrench',
  logs: 'terminal',
  settings: 'settings',
};
const ACCENTS = ['gold', 'cyan', 'violet', 'emerald', 'rose'];

const state = {
  config: null,
  appInfo: null,
  hardware: null,
  validation: null,
  validationError: null,
  status: null,
  page: 'overview',
  busy: new Set(),
  shot: false,
  ready: false,
  pendingLaunch: false,
  preloadProfileId: null,
  rev: 0,
  saveTimer: null,
  saveChain: Promise.resolve(),
  saveFlash: null,
  runtimeTimer: null,
  logTimer: null,
  modal: null,
  confirm: null,
  cache: null,
  mods: null,
  backups: null,
  update: null,
  updateChecked: false,
  exitCodes: [],
  exitResult: null,
  exitInput: '',
  heapResult: null,
  packResult: null,
  ini: { files: [], active: null, text: '', original: '', meta: null, eol: '\n' },
  logs: { files: [], active: 'session', text: '', meta: null, tail: true, initialized: false },
  errors: [],
};

const view = document.getElementById('view');
const nav = document.getElementById('nav');
const modalRoot = document.getElementById('modalRoot');
const toastsEl = document.getElementById('toasts');
const saveState = document.getElementById('saveState');

/* ---------------------------------------------------------------
   helpers
--------------------------------------------------------------- */

const ESC_MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (char) => ESC_MAP[char]);
}

function truncate(value, max = 34) {
  const text = String(value ?? '');
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

function fmtBytes(bytes) {
  const n = Number(bytes) || 0;
  if (n <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  const exp = Math.min(units.length - 1, Math.floor(Math.log(n) / Math.log(1024)));
  const value = n / 1024 ** exp;
  return `${value >= 100 || exp === 0 ? Math.round(value) : value.toFixed(1)} ${units[exp]}`;
}

function fmtDuration(ms) {
  const total = Math.max(0, Math.round((Number(ms) || 0) / 1000));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  if (h) return `${h}h ${String(m).padStart(2, '0')}m`;
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function fmtRelative(iso) {
  if (!iso) return '—';
  const diff = Date.now() - new Date(iso).getTime();
  if (!Number.isFinite(diff)) return '—';
  if (diff < 45_000) return 'just now';
  const mins = Math.round(diff / 60_000);
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days}d ago`;
  return new Date(iso).toLocaleDateString();
}

function fmtDate(iso) {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return '—';
  }
}

function profile() {
  return state.config.profiles[state.config.activeProfile] || state.config.profiles['series-x'];
}
function profilePath() {
  return `profiles.${state.config.activeProfile}`;
}
function activeProfileId() {
  return state.config.activeProfile;
}
function isRunning() {
  return !!state.status?.running;
}

function getPath(obj, path) {
  return path.split('.').reduce((acc, key) => (acc == null ? acc : acc[key]), obj);
}
function setPath(obj, path, value) {
  const parts = path.split('.');
  let cursor = obj;
  for (let i = 0; i < parts.length - 1; i += 1) {
    const key = parts[i];
    if (!cursor[key] || typeof cursor[key] !== 'object') cursor[key] = {};
    cursor = cursor[key];
  }
  cursor[parts[parts.length - 1]] = value;
}
function deleteEnvKey(key) {
  delete state.config.profiles[state.config.activeProfile].env[key];
}

function badge(status, text) {
  return `<span class="badge ${esc(status)}">${esc(text)}</span>`;
}
function statusIcon(status, name) {
  const map = { ok: 'check', warn: 'alert', fail: 'x', info: 'info' };
  return `<span class="check-icon ${esc(status)}">${icon(name || map[status] || 'info')}</span>`;
}

function optionsHtml(options, current) {
  return options
    .map((option) => {
      const value = Array.isArray(option) ? option[0] : option.value;
      const label = Array.isArray(option) ? option[1] : option.label;
      const selected = String(value) === String(current ?? '') ? ' selected' : '';
      return `<option value="${esc(value)}"${selected}>${esc(label)}</option>`;
    })
    .join('');
}

function fieldRow(label, help, control) {
  return `<div class="field">
    <div class="field-info">
      <div class="field-label">${label}</div>
      ${help ? `<div class="field-help">${help}</div>` : ''}
    </div>
    <div class="field-control">${control}</div>
  </div>`;
}

function envSelect(key, options, placeholder = 'Auto (unset)') {
  const current = profile().env?.[key] ?? '';
  return `<select class="select" data-bind="${profilePath()}.env.${key}" data-kind="env">
    ${optionsHtml([{ value: '', label: placeholder }, ...options], current)}
  </select>`;
}

function envInput(key, { placeholder = '', width = 'w-md', type = 'text' } = {}) {
  const value = profile().env?.[key] ?? '';
  return `<input class="input ${width}" type="${type}" data-bind="${profilePath()}.env.${key}" data-kind="env" value="${esc(value)}" placeholder="${esc(placeholder)}" />`;
}

function toggleEnv(label, key, help) {
  const value = profile().env?.[key];
  const checked = value === '1';
  return fieldRow(
    label,
    help,
    `<label class="switch" title="Off writes 0. Remove the variable in Settings → Advanced variables to use the larp default.">
      <input type="checkbox" data-kind="toggle" data-bind="${profilePath()}.env.${key}" data-on="1" data-off="0" ${checked ? 'checked' : ''} aria-label="${esc(label)}" />
      <span class="track"></span>
    </label>`,
  );
}

function togglePref(key, label, help) {
  const checked = !!state.config.prefs[key];
  return fieldRow(
    label,
    help,
    `<label class="switch">
      <input type="checkbox" data-kind="bool" data-bind="prefs.${key}" ${checked ? 'checked' : ''} aria-label="${esc(label)}" />
      <span class="track"></span>
    </label>`,
  );
}

function cardHead(iconName, title, sub, actions = '') {
  return `<div class="card-head">
    <div class="card-icon">${icon(iconName)}</div>
    <div>
      <h3 class="card-title">${esc(title)}</h3>
      ${sub ? `<p class="card-sub">${esc(sub)}</p>` : ''}
    </div>
    ${actions ? `<div class="card-actions">${actions}</div>` : ''}
  </div>`;
}

/* ---------------------------------------------------------------
   chrome
--------------------------------------------------------------- */

function setMarks() {
  document.getElementById('titleMark').innerHTML = MARK;
  document.getElementById('brandMark').innerHTML = MARK;
}

function injectNavIcons() {
  document.querySelectorAll('[data-nav]').forEach((button) => {
    const slot = button.querySelector('.nav-ico');
    if (slot) slot.innerHTML = icon(NAV_ICONS[button.dataset.nav] || 'dot');
  });
  const arrow = document.querySelector('.sys-arrow');
  if (arrow) arrow.innerHTML = icon('chevronRight', 'icon-sm');
}

function updateChrome() {
  if (!state.config) return;
  const prefs = state.config.prefs;
  document.body.dataset.accent = ACCENTS.includes(prefs.accent) ? prefs.accent : 'gold';
  document.body.classList.toggle('reduce-motion', !!prefs.reduceMotion || state.shot);

  const v = state.validation;
  const running = isRunning();
  const ready = !!v?.ready;
  const fail = !!v && !v.ready;

  document.querySelectorAll('.nav-item').forEach((item) => {
    item.classList.toggle('active', item.dataset.nav === state.page);
  });

  const live = document.getElementById('titleStatus');
  if (live) {
    let cls = 'live-pill';
    let text = 'Checking…';
    if (running) {
      cls += ' running';
      text = `${state.status?.purpose === 'preload' ? 'Preloading' : 'Running'} · ${state.status.profileLabel || 'Session'}`;
    } else if (ready) {
      cls += ' ready';
      text = 'System ready';
    } else if (fail) {
      cls += ' error';
      text = 'Setup required';
    }
    live.className = cls;
    live.innerHTML = `<span class="status-dot"></span> ${esc(text)}`;
  }

  const dot = document.getElementById('sysDot');
  const label = document.getElementById('sysLabel');
  const sub = document.getElementById('sysSub');
  if (dot) dot.className = `sys-dot ${ready ? 'ok' : fail ? 'bad' : 'warn'}`;
  if (label) {
    label.textContent = ready
      ? 'System ready'
      : v
        ? `${v.requiredPassed}/${v.requiredTotal} required checks`
        : 'Scanning install…';
  }
  if (sub) {
    const root = v?.paths?.root || state.config.launcherRoot;
    sub.textContent = root ? truncate(root, 30) : 'bin\\larp.exe not found';
  }

  const version = document.getElementById('appVersion');
  if (version && state.appInfo) version.textContent = `v${state.appInfo.version}`;

  const sysCard = document.querySelector('.sys-card');
  if (sysCard && v?.paths?.root) sysCard.title = v.paths.root;
}

function flashSaved() {
  if (!saveState) return;
  saveState.textContent = 'Saved';
  saveState.classList.add('show');
  clearTimeout(state.saveFlash);
  state.saveFlash = setTimeout(() => saveState.classList.remove('show'), 1400);
}

/* ---------------------------------------------------------------
   config persistence
--------------------------------------------------------------- */

function scheduleSave(immediate = false) {
  state.rev += 1;
  const rev = state.rev;
  clearTimeout(state.saveTimer);
  const run = () => {
    const payload = JSON.parse(JSON.stringify(state.config));
    state.saveChain = state.saveChain
      .then(() => api.config.save(payload))
      .then((res) => {
        if (!res?.ok) {
          toast(res?.error || 'Could not save settings.', 'err');
          return;
        }
        if (rev === state.rev) state.config = res.config;
        flashSaved();
      })
      .catch((error) => toast(String(error), 'err'));
  };
  state.saveTimer = setTimeout(run, immediate ? 0 : 350);
}

function bindValue(el) {
  const path = el.dataset.bind;
  if (!path) return;
  const kind = el.dataset.kind || 'text';
  const profileMode = path.startsWith('profiles.') && path.includes('.env.');

  let value;
  if (kind === 'bool') value = !!el.checked;
  else if (kind === 'toggle') value = el.checked ? el.dataset.on ?? '1' : el.dataset.off ?? '0';
  else value = el.value;

  if (kind === 'env' && value === '') {
    const key = path.split('.').pop();
    deleteEnvKey(key);
  } else if (kind === 'args') {
    setPath(
      state.config,
      path,
      String(value)
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean),
    );
  } else if (kind === 'active-profile') {
    setPath(state.config, path, value);
    state.config.activeProfile = value;
  } else if (kind === 'ds-color') {
    const hex = String(value).replace('#', '').toUpperCase();
    state.config.profiles[state.config.activeProfile].env.LARP_DS_LIGHTBAR = hex;
  } else if (kind === 'env-range') {
    state.config.profiles[state.config.activeProfile].env[el.dataset.key] = String(value);
    const out = el.closest('.field-control')?.querySelector('.range-value');
    if (out) {
      const num = Number(value);
      out.textContent = `${num > 0 ? '+' : ''}${num.toFixed(1)}`;
    }
  } else {
    setPath(state.config, path, value);
    if (profileMode && value === '') {
      const key = path.split('.').pop();
      deleteEnvKey(key);
    }
  }

  scheduleSave();
  if (el.dataset.rerender === '1') {
    setTimeout(() => render(), 0);
  }
  if (kind === 'bool' && (path === 'prefs.reduceMotion' || path === 'prefs.accent')) {
    updateChrome();
  }
}

/* ---------------------------------------------------------------
   navigation & loading
--------------------------------------------------------------- */

function navigate(page, options = {}) {
  const target = PAGE_IDS.includes(page) ? page : 'overview';
  state.page = target;
  if (!options.keepScroll) view.scrollTop = 0;
  render();
  ensureLogTimer();
  loadPageData(target);
}

function render() {
  if (!state.config) return;
  document.body.dataset.accent = state.config.prefs.accent || 'gold';
  document.body.classList.toggle('reduce-motion', !!state.config.prefs.reduceMotion || state.shot);
  const renderer = {
    overview: renderOverview,
    setup: renderSetup,
    performance: renderPerformance,
    input: renderInput,
    tools: renderTools,
    logs: renderLogs,
    settings: renderSettings,
  }[state.page];
  view.innerHTML = `<div class="page">${renderer ? renderer() : ''}</div>`;
  updateChrome();
  updateRuntime();
}

function refreshIf(...pages) {
  if (pages.includes(state.page)) render();
}

function loadPageData(page) {
  if (page === 'tools') loadToolsData();
  if (page === 'logs') loadLogsData();
}

async function loadHardware(force = false) {
  if (state.busy.has('hardware')) return;
  state.busy.add('hardware');
  try {
    const result = await api.system.hardware(force);
    state.hardware = result;
    refreshIf('overview', 'tools', 'performance');
    updateChrome();
  } finally {
    state.busy.delete('hardware');
  }
}

async function loadValidation(payload) {
  if (state.busy.has('validation')) return state.validation;
  state.busy.add('validation');
  try {
    const result = await api.install.validate(payload || {});
    if (result?.ok) {
      state.validation = result;
      state.validationError = null;
      let changed = false;
      if (result.normalizedRoot && state.config.launcherRoot && result.normalizedRoot !== state.config.launcherRoot) {
        state.config.launcherRoot = result.normalizedRoot;
        changed = true;
      }
      if (result.normalizedGameRoot && result.normalizedGameRoot !== state.config.gameRoot) {
        state.config.gameRoot = result.normalizedGameRoot;
        changed = true;
      }
      if (changed) scheduleSave();
    } else {
      state.validationError = result?.error || 'Validation failed.';
    }
    refreshIf('overview', 'setup', 'performance', 'input', 'tools');
    updateChrome();
  } finally {
    state.busy.delete('validation');
  }
  return state.validation;
}

async function loadCache() {
  try {
    const result = await api.tools.cacheStats();
    state.cache = result?.ok ? result : { exists: false, error: result?.error };
    refreshIf('tools', 'overview');
  } catch (error) {
    state.cache = { exists: false, error: String(error) };
  }
}

async function loadMods() {
  try {
    const result = await api.tools.modsList();
    state.mods = result?.ok ? result : { enabled: [], disabled: [], error: result?.error };
    refreshIf('tools', 'input');
  } catch (error) {
    state.mods = { enabled: [], disabled: [], error: String(error) };
  }
}

async function loadBackups() {
  try {
    const result = await api.tools.backupList();
    state.backups = result?.ok ? result.backups : [];
    refreshIf('tools');
  } catch {
    state.backups = [];
  }
}

async function loadUpdate(force = false) {
  if (state.busy.has('update')) return;
  state.busy.add('update');
  refreshIf('tools');
  try {
    const result = await api.system.checkUpdate(force);
    state.update = result;
    state.updateChecked = true;
  } finally {
    state.busy.delete('update');
    refreshIf('tools');
  }
}

async function loadToolsData() {
  await Promise.all([
    state.cache ? null : loadCache(),
    state.mods ? null : loadMods(),
    state.backups ? null : loadBackups(),
  ]);
  if (!state.update && !state.updateChecked && state.config.prefs.autoCheckUpdates) loadUpdate();
  if (!state.exitCodes.length) {
    try {
      const result = await api.tools.exitCodes();
      if (result?.ok) state.exitCodes = result.codes;
    } catch {
      /* ignore */
    }
  }
  refreshIf('tools');
}

async function loadLogsData() {
  try {
    const result = await api.tools.logsList();
    state.logs.files = (result?.ok ? result.files : []).filter((file) => /\.(log|txt)$/i.test(file.name));
  } catch {
    state.logs.files = [];
  }
  const valid = state.logs.active === 'session' || state.logs.files.some((f) => f.path === state.logs.active);
  if (!valid) state.logs.active = state.logs.files[0]?.path || 'session';
  if (
    !state.logs.initialized &&
    !isRunning() &&
    !(state.status?.lastLines || []).length &&
    state.logs.files.length
  ) {
    const preferred =
      state.logs.files.find((file) => /\.(log|txt)$/i.test(file.name)) || state.logs.files[0];
    state.logs.active = preferred.path;
  }
  state.logs.initialized = true;
  await refreshLogData();
  refreshIf('logs');
  ensureLogTimer();
}

async function refreshLogData() {
  if (state.logs.active === 'session') {
    state.logs.text = '';
    state.logs.meta = null;
    return;
  }
  try {
    const result = await api.tools.logRead(state.logs.active);
    if (result?.ok) {
      state.logs.text = result.text || '';
      state.logs.meta = { size: result.size, truncated: result.truncated, modified: result.modified };
    } else {
      state.logs.text = result?.error || 'Could not read the log file.';
      state.logs.meta = null;
    }
  } catch (error) {
    state.logs.text = String(error);
  }
}

/* ---------------------------------------------------------------
   overview
--------------------------------------------------------------- */

function renderOverview() {
  const p = profile();
  const v = state.validation;
  const hw = state.hardware;
  const gpu = hw?.primaryGpu;
  const running = isRunning();
  const preloading = running && state.status?.purpose === 'preload';
  const ready = !!v?.ready;
  const score = v?.score ?? 0;

  const title = preloading
    ? `Preparing <span class="accent-text">shaders.</span>`
    : running
      ? `Session <span class="accent-text">in progress.</span>`
      : ready
        ? `Ready to <span class="accent-text">launch.</span>`
        : `Finish the <span class="accent-text">setup.</span>`;

  const sub = preloading
    ? 'The pipeline preload pass is running. The game will close itself once the pipeline list and blobs are written — your next launch starts with a warm shader cache.'
    : running
      ? `${p.label} is running. You can close this window — the game keeps going. Use Stop only if you need to end it.`
      : ready
        ? 'All required checks passed. Launch the compatibility layer and wait for the shader counter to reach 100% before touching the controls.'
        : 'Point Titan at your Larp folder and your game dump. The launcher checks every required file before it lets you play.';

  const selectedResolution = p.ini?.resolution || 'Auto';
  const lightbar = p.env?.LARP_DS_LIGHTBAR;
  const lastPreload = state.config.lastPreload;
  const preloadReady = (state.cache?.files || 0) > 0;

  const hero = `<section class="hero">
    <div class="hero-content">
      <span class="hero-eyebrow"><span class="status-dot"></span> Xbox Series → Windows compatibility</span>
      <h1 class="hero-title">${title}</h1>
      <p class="hero-sub">${esc(sub)}</p>
      <div class="hero-actions">
        ${
          running
            ? `<button class="btn btn-primary btn-lg" data-action="stop">${icon('stop')} ${preloading ? 'Stop preload' : 'Stop session'}</button>
               <div class="hero-session"><span class="timer" data-runtime>00:00</span><span>${preloading ? 'preloading' : 'elapsed'}</span></div>`
            : `<button class="btn btn-primary btn-lg" data-action="launch">${icon('play')} Launch ${esc(p.label)} <span class="kbd">Ctrl ↵</span></button>
               <button class="btn btn-secondary" data-action="openProfiles">${icon('sliders')} ${esc(p.label)} ${icon('chevronDown', 'icon-sm')}</button>
               ${
                 ready
                   ? `<button class="btn btn-secondary" data-action="preload" title="Runs LARP_PRELOAD=1 before you play">${icon('layers')} Preload shaders</button>`
                   : `<button class="btn btn-ghost" data-action="nav" data-page="setup">${icon('folder')} Set up install</button>`
               }`
        }
      </div>
      <div class="hero-chips">
        <span class="hero-chip">${icon('monitor')} <strong>${gpu ? esc(truncate(gpu.name, 26)) : 'GPU scanning…'}</strong></span>
        <span class="hero-chip">${icon('chip')} <strong>${gpu?.vramGB ? `${gpu.vramGB} GB` : 'VRAM —'}</strong></span>
        <span class="hero-chip">${icon('sliders')} <strong>${esc(p.label)}</strong></span>
        <span class="hero-chip">${icon('monitor')} <strong>${esc(selectedResolution)}</strong></span>
        ${
          state.config.prefs.preloadBeforeLaunch
            ? `<span class="hero-chip">${icon('layers')} <strong>Preload on</strong></span>`
            : ''
        }
      </div>
    </div>
    <div class="hero-art ${running ? 'is-running' : ''}">
      <div class="hero-glow"></div>
      <div class="orbit"></div>
      <div class="orbit-b"></div>
      <div class="hero-mark">${MARK}</div>
      <div class="hero-tag t1"><span class="status-dot"></span> ${preloading ? 'Preloading' : running ? 'Session live' : ready ? 'Ready' : 'Setup needed'}</div>
      <div class="hero-tag t2"><strong>${esc(p.label)}</strong> profile</div>
      <div class="hero-tag t3">${icon('chip', 'icon-sm')} ${gpu?.vramGB ? `${gpu.vramGB} GB VRAM` : 'VRAM unknown'}</div>
      <div class="hero-tag t4">${icon('gamepad', 'icon-sm')} ${lightbar === 'off' ? 'Lightbar off' : p.env?.LARP_CONTROLS ? `Input: ${esc(p.env.LARP_CONTROLS)}` : 'Input auto'}</div>
    </div>
  </section>`;

  const checks = v
    ? [...v.checks.filter((c) => c.required), ...v.checks.filter((c) => !c.required)].slice(0, 6)
    : [];
  const checkRows = checks.length
    ? checks
        .map(
          (c) => `<div class="check-row">
            ${statusIcon(c.status)}
            <div class="check-copy">
              <div class="check-label">${esc(c.label)}</div>
              <div class="check-detail" title="${esc(c.detail)}">${esc(c.detail)}</div>
              ${c.fix && c.status !== 'ok' ? `<div class="check-fix">${esc(c.fix)}</div>` : ''}
            </div>
          </div>`,
        )
        .join('')
    : `<div class="loading-row"><span class="spinner"></span> Checking installation…</div>`;

  const readiness = `<div class="card">
    <div class="readiness-top">
      <div class="ring" style="--score:${score * 3.6}deg">
        <div class="ring-value">${score}<small>%</small></div>
      </div>
      <div class="readiness-copy">
        <h3>${ready ? 'System ready' : v ? 'Needs attention' : 'Scanning install'}</h3>
        <p>${ready ? 'Required files are in place.' : v ? `${v.failures} blocking · ${v.warnings} warning${v.warnings === 1 ? '' : 's'}` : 'Reading the launcher folder…'}</p>
      </div>
      <div class="card-actions">
        <button class="btn btn-sm btn-secondary" data-action="validate" ${state.busy.has('validation') ? 'disabled' : ''}>${state.busy.has('validation') ? '<span class="spinner"></span>' : icon('refresh', 'icon-sm')} Re-check</button>
      </div>
    </div>
    <div class="check-list">${checkRows}</div>
    <div class="card-foot">
      <span>${v ? `Validated ${fmtRelative(v.validatedAt)}` : 'Waiting for scan'}</span>
      <span class="inline" style="margin-left:auto"><button class="link-btn" data-action="nav" data-page="setup">Open diagnostics →</button></span>
    </div>
  </div>`;

  const quick = `<div class="card">
    ${cardHead('zap', 'Quick tools', 'Maintenance without leaving the launcher')}
    <div class="quick-grid">
      <button class="quick-btn" data-action="quick:cache">
        <span class="quick-ico">${icon('disk')}</span>
        <span class="quick-copy"><strong>Clear shader cache</strong><span>${state.cache ? (state.cache.exists ? fmtBytes(state.cache.bytes) : 'Cache empty') : 'Scan cache'}</span></span>
      </button>
      <button class="quick-btn" data-action="quick:pack">
        <span class="quick-ico">${icon('package')}</span>
        <span class="quick-copy"><strong>Pack logs</strong><span>larp zip-logs</span></span>
      </button>
      <button class="quick-btn" data-action="quick:backup">
        <span class="quick-ico">${icon('save')}</span>
        <span class="quick-copy"><strong>Back up saves</strong><span>${state.backups?.length ? `${state.backups.length} archive${state.backups.length === 1 ? '' : 's'}` : 'saves + storage'}</span></span>
      </button>
      <button class="quick-btn" data-action="quick:update">
        <span class="quick-ico">${icon('download')}</span>
        <span class="quick-copy"><strong>Check updates</strong><span>${state.busy.has('update') ? 'Checking…' : state.update?.ok ? esc(state.update.tag || 'latest') : 'GitHub releases'}</span></span>
      </button>
      <button class="quick-btn span-2" data-action="preload" ${running || !preloadReady ? 'disabled' : ''}>
        <span class="quick-ico">${icon('layers')}</span>
        <span class="quick-copy">
          <strong>${preloading ? 'Preload running…' : 'Preload shaders'}</strong>
          <span>${preloading ? 'Pipeline pass in progress' : lastPreload ? `Last pass ${fmtRelative(lastPreload.at)}${lastPreload.ok ? '' : ' · failed'}${state.config.prefs.preloadBeforeLaunch ? ' · auto before launch' : ''}` : preloadReady ? 'Warm the pipeline cache before playing' : 'Normal launch first to build the pipeline list'}</span>
        </span>
      </button>
    </div>
  </div>`;

  const history = state.config.history || [];
  const activity = `<div class="card">
    ${cardHead('clock', 'Recent sessions', 'Launch results and exit codes')}
    ${
      history.length
        ? `<div class="activity-list">${history
            .slice(0, 5)
            .map((entry) => {
              const dotClass = entry.exitCode === 0 ? '' : entry.exitCode == null ? 'amber' : 'bad';
              return `<div class="activity-row">
                <span class="activity-dot ${dotClass}"></span>
                <div class="activity-main">
                  <strong>${esc(entry.profileLabel || entry.profileId || 'Session')}</strong>
                  <span>${entry.explanation ? esc(entry.explanation.title) : entry.exitCode == null ? 'No exit code' : `Exit ${entry.exitCode}`}</span>
                </div>
                <div class="activity-meta">
                  <span>${fmtRelative(entry.at)}</span>
                  <span class="mono">${fmtDuration(entry.durationMs)}</span>
                </div>
              </div>`;
            })
            .join('')}</div>`
        : `<div class="empty">
            <span class="empty-ico">${icon('clock')}</span>
            <strong>No sessions yet</strong>
            <span>Your launch history, duration and exit codes appear here after the first run.</span>
          </div>`
    }
    <div class="card-foot">
      <span>${history.length ? `${history.length} recorded` : 'Waiting for first launch'}</span>
      <button class="link-btn" style="margin-left:auto" data-action="nav" data-page="logs">Open logs →</button>
    </div>
  </div>`;

  const hint = v && !v.ready && v.failures
    ? `<div class="note warn">${icon('alert')} <span><strong>${v.failures} required check${v.failures === 1 ? '' : 's'} failed.</strong> Fix them in Setup — a launch without bin\\larp.exe and a complete game dump will fail.</span></div>`
    : '';

  return `<header class="page-head">
      <div class="page-head-copy">
        <div class="eyebrow"><span class="status-dot"></span> Overview</div>
        <h1 class="page-title">Command centre</h1>
        <p class="page-sub">Everything for a clean launch: paths, profiles, diagnostics and maintenance.</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-secondary" data-action="validate">${icon('refresh', 'icon-sm')} Run checks</button>
        <button class="btn btn-ghost" data-action="nav" data-page="settings">${icon('settings', 'icon-sm')} Settings</button>
      </div>
    </header>
    ${hero}
    ${hint}
    <div class="overview-grid mt-16">
      ${readiness}
      <div class="stack">
        ${quick}
        ${activity}
      </div>
    </div>`;
}

/* ---------------------------------------------------------------
   setup
--------------------------------------------------------------- */

function pathCard(kind, title, sub, iconName, value, status, options) {
  const has = !!value;
  return `<div class="card path-card">
    <div class="path-head">
      <div class="card-icon ${status === 'ok' ? '' : 'neutral'}">${icon(iconName)}</div>
      <div>
        <h3 class="card-title">${esc(title)}</h3>
        <p class="card-sub">${esc(sub)}</p>
      </div>
      <div class="path-state">${status === 'ok' ? badge('ok', 'Detected') : has ? badge('warn', 'Check') : badge('', 'Not set')}</div>
    </div>
    <div class="path-box">
      ${icon('folder', 'icon-sm')}
      <span class="path-code ${has ? '' : 'empty'}">${has ? esc(value) : 'No folder selected yet'}</span>
      ${has ? `<button class="btn btn-icon btn-sm btn-ghost" data-action="copy" data-copy="${esc(value)}" title="Copy path">${icon('copy', 'icon-sm')}</button>` : ''}
      ${has ? `<button class="btn btn-icon btn-sm btn-ghost" data-action="setup:open" data-kind="${kind}" title="Open folder">${icon('external', 'icon-sm')}</button>` : ''}
    </div>
    <div class="path-actions">
      <button class="btn btn-sm btn-primary" data-action="setup:pick" data-kind="${kind}">${icon('folder', 'icon-sm')} ${has ? 'Change' : 'Browse'}</button>
      <button class="btn btn-sm btn-secondary" data-action="setup:autoDetect">${icon('search', 'icon-sm')} Auto-detect</button>
      ${has ? `<button class="btn btn-sm btn-ghost" data-action="setup:clear" data-kind="${kind}">Clear</button>` : ''}
    </div>
    <div class="path-hint">${options.hint}</div>
  </div>`;
}

function renderSetup() {
  const v = state.validation;
  const root = v?.paths?.root || state.config.launcherRoot;
  const game = v?.paths?.gameRoot || state.config.gameRoot;
  const checks = v?.checks || [];
  const structure = v?.structure || {};
  const inv = [
    ['bin', 'bin'],
    ['dlss', 'dlss'],
    ['fsr', 'fsr'],
    ['d3d12', 'D3D12'],
    ['shaderReplace', 'shader-replace'],
    ['cache', 'cache'],
    ['mods', 'mods'],
    ['logs', 'logs'],
    ['optionsIni', 'options.ini'],
    ['settingsIni', 'settings.ini'],
    ['controlsIni', 'controls.ini'],
    ['gameDirTxt', 'game-dir.txt'],
  ];
  const inventory = inv
    .map(([key, label]) => `<span class="inv-chip ${structure[key] ? '' : 'off'}">${icon(structure[key] ? 'check' : 'minus', 'icon-sm')} ${esc(label)}</span>`)
    .join('');

  const diag = checks.length
    ? checks
        .map(
          (c) => `<div class="diag-row">
            ${statusIcon(c.status)}
            <div class="diag-main">
              <div class="diag-label">${esc(c.label)} ${c.required ? badge('', 'Required') : ''} ${c.status === 'warn' ? badge('warn', 'Warning') : ''}</div>
              <div class="diag-detail">${esc(c.detail)}</div>
              ${c.fix && c.status !== 'ok' ? `<div class="diag-fix">${icon('arrowRight', 'icon-sm')} ${esc(c.fix)}</div>` : ''}
            </div>
          </div>`,
        )
        .join('')
    : `<div class="loading-row"><span class="spinner"></span> Scanning installation…</div>`;

  const gameInfo = v?.game;
  const packages = `<div class="card">
    ${cardHead('package', 'Game packages', 'What the launcher found in the game folder')}
    <div class="kv-grid">
      <div class="kv"><div class="kv-label">Executable</div><div class="kv-value">${gameInfo?.exe?.exists ? 'game_scarlett_master.exe' : 'Not found'}</div></div>
      <div class="kv"><div class="kv-label">RPF packages</div><div class="kv-value">${gameInfo?.rpf?.count ?? 0} · ${fmtBytes(gameInfo?.rpf?.bytes || 0)}</div></div>
      <div class="kv"><div class="kv-label">Texture database</div><div class="kv-value">${gameInfo?.ttdb?.exists ? fmtBytes(gameInfo.ttdb.size) : 'Not found'}</div></div>
      <div class="kv"><div class="kv-label">Executable size</div><div class="kv-value">${fmtBytes(gameInfo?.exe?.size || 0)}</div></div>
    </div>
    ${gameInfo?.ttdb?.exists && gameInfo.ttdb.size !== 34411776 ? `<div class="note warn">${icon('alert')} <span>ttdb_graphics.ttpf should be <strong>34,411,776 bytes</strong>. Some repacks ship a truncated file.</span></div>` : ''}
    ${gameInfo?.rpf?.count ? `<div class="card-foot"><span class="mono" title="${esc(gameInfo.rpf.names.join(', '))}">${esc(gameInfo.rpf.names.slice(0, 3).join(' · '))}${gameInfo.rpf.count > 3 ? ' …' : ''}</span></div>` : ''}
  </div>`;

  const folderCard = `<div class="card">
    ${cardHead('folderOpen', 'Folder inventory', 'Runtime modules larp.exe expects next to it')}
    <div class="inventory">${inventory}</div>
    <div class="card-foot">
      <span>${v?.paths?.root ? truncate(v.paths.root, 44) : 'Select a launcher folder to inspect it'}</span>
      ${v?.paths?.root ? `<button class="link-btn" style="margin-left:auto" data-action="setup:open" data-kind="launcher">Open folder →</button>` : ''}
    </div>
  </div>`;

  return `<header class="page-head">
      <div class="page-head-copy">
        <div class="eyebrow"><span class="status-dot"></span> Setup</div>
        <h1 class="page-title">Paths &amp; diagnostics</h1>
        <p class="page-sub">The launcher needs the Larp package folder and a complete game dump. Nothing is installed or modified without asking.</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-secondary" data-action="setup:copyReport">${icon('copy', 'icon-sm')} Copy report</button>
        <button class="btn btn-secondary" data-action="setup:writeGameDir" ${game ? '' : 'disabled'} title="Writes game-dir.txt for the stock series-*.cmd / launch.ps1">${icon('file', 'icon-sm')} Write game-dir.txt</button>
        <button class="btn btn-secondary" data-action="setup:autoDetect">${icon('search', 'icon-sm')} Auto-detect</button>
        <button class="btn btn-ghost" data-action="setup:configure" ${root ? '' : 'disabled'}>${icon('terminal', 'icon-sm')} Run configure.cmd</button>
      </div>
    </header>
    <div class="grid cols-2">
      ${pathCard('launcher', 'Launcher folder', 'Contains bin\\larp.exe and the runtime folders', 'folder', v?.paths?.root || state.config.launcherRoot, v?.paths?.root ? 'ok' : 'bad', {
        hint: 'Extract the <strong>FULL</strong> release zip first. Titan expects <code>bin\\larp.exe</code>, <code>dlss</code>, <code>fsr</code>, <code>D3D12</code> and <code>shader-replace</code> in the same package.',
      })}
      ${pathCard('game', 'Game folder', 'Contains game_scarlett_master.exe and the .rpf packages', 'database', v?.paths?.gameRoot || state.config.gameRoot, v?.game?.exe?.exists ? 'ok' : 'bad', {
        hint: 'Select the unpacked game folder itself — not its parent. The <code>data\\ttdb\\graphics</code> subfolder is required too. Direct mode reads this path itself; <strong>Write game-dir.txt</strong> is only needed for the stock series-*.cmd.',
      })}
    </div>
    <div class="grid cols-2 mt-16">
      ${packages}
      ${folderCard}
    </div>
    <div class="card mt-16">
      <div class="card-head">
        <div class="card-icon">${icon('shield')}</div>
        <div>
          <h3 class="card-title">Environment checks</h3>
          <p class="card-sub">${v ? `${v.requiredPassed}/${v.requiredTotal} required checks passed · ${v.warnings} warning${v.warnings === 1 ? '' : 's'}` : 'Scanning installation…'}</p>
        </div>
        <div class="card-actions">
          ${v ? badge(v.ready ? 'ok' : 'fail', v.ready ? 'Ready' : 'Blocked') : ''}
          <button class="btn btn-sm btn-secondary" data-action="validate" ${state.busy.has('validation') ? 'disabled' : ''}>${icon('refresh', 'icon-sm')} Re-check</button>
        </div>
      </div>
      <div class="diag-list">${diagnosticsList(diag)}</div>
      ${state.validationError ? `<div class="note danger">${icon('alert')} <span>${esc(state.validationError)}</span></div>` : ''}
    </div>`;
}

function diagnosticsList(html) {
  return html;
}

/* ---------------------------------------------------------------
   performance
--------------------------------------------------------------- */

function renderPerformance() {
  const p = profile();
  const hw = state.hardware;
  const rec = hw?.recommendation;
  const exp = p.env?.LARP_EXPOSURE;
  const expValue = exp === undefined || exp === '' ? 0 : Number(exp) || 0;
  const lastPreload = state.config.lastPreload;
  const preloading = isRunning() && state.status?.purpose === 'preload';
  const threadValue = String(p.env?.LARP_PRELOAD_THREADS || '');
  const threadOptions = [
    ['low', 'Low'],
    ['medium', 'Medium'],
    ['high', 'High (75% default)'],
    ['max', 'Max'],
  ];
  if (threadValue && !['low', 'medium', 'high', 'max'].includes(threadValue) && /^\d{1,2}$/.test(threadValue)) {
    threadOptions.push([threadValue, `${threadValue} threads (custom)`]);
  }

  const profileSwitch = `<div class="segmented">
    ${Object.entries(state.config.profiles)
      .map(
        ([id, value]) =>
          `<button class="seg-btn ${id === state.config.activeProfile ? 'active' : ''}" data-action="setProfile" data-profile="${esc(id)}">${esc(value.label)}</button>`,
      )
      .join('')}
  </div>`;

  const display = `<div class="card form-card">
    ${cardHead('monitor', 'Display & presentation', 'Written to settings.ini on launch when a value is set')}
    ${fieldRow(
      'Output resolution',
      'Patched into <code>settings.ini</code> as <code>resolution</code>. Leave on Auto to keep the game’s own value.',
      `<select class="select" data-bind="${profilePath()}.ini.resolution">
        ${optionsHtml(
          [
            { value: '', label: 'Auto (leave file alone)' },
            { value: '1280x720', label: '1280 × 720 (720p)' },
            { value: '1664x936', label: '1664 × 936 (936p)' },
            { value: '1920x1080', label: '1920 × 1080 (1080p)' },
            { value: '2560x1440', label: '2560 × 1440 (1440p)' },
            { value: '3840x2160', label: '3840 × 2160 (4K)' },
          ],
          p.ini?.resolution || '',
        )}
      </select>`,
    )}
    ${fieldRow('Display mode', 'Borderless is the safest option for overlays and fast alt-tab.', envSelect('LARP_DISPLAY_MODE', [
      ['borderless', 'Borderless'],
      ['fullscreen', 'Fullscreen'],
      ['windowed', 'Windowed'],
    ]))}
    ${fieldRow(
      'Frame-rate cap',
      'Patched into <code>options.ini</code> as <code>frame_rate</code>. The stock launch script accepts 30, 40 or 60.',
      `<select class="select" data-bind="${profilePath()}.ini.frame_rate">
        ${optionsHtml(
          [
            { value: '', label: 'Auto (leave file alone)' },
            { value: '30', label: '30 FPS' },
            { value: '40', label: '40 FPS' },
            { value: '60', label: '60 FPS' },
          ],
          p.ini?.frame_rate || '',
        )}
      </select>`,
    )}
    ${fieldRow('Refresh rate', 'Forces an output refresh rate. Leave empty to follow the desktop.', `<div class="control-row">${envInput('LARP_DISPLAY_REFRESH', { placeholder: 'Auto', width: 'w-sm', type: 'number' })}<span class="input-suffix">Hz</span></div>`)}
    ${toggleEnv('HDR10 output', 'LARP_HDR', 'Requests a native HDR10 swapchain. Requires an HDR-capable display and Windows HDR enabled.')}
    ${fieldRow(
      'Live exposure',
      'Adjusts the game brightness from −2.0 to +2.0 EV. Takes effect at launch.',
      `<div class="range-wrap">
        <input type="range" min="-2" max="2" step="0.1" value="${expValue}" data-kind="env-range" data-key="LARP_EXPOSURE" data-bind="${profilePath()}.env.LARP_EXPOSURE" aria-label="Exposure" />
        <span class="range-value">${exp === undefined || exp === '' ? '—' : `${expValue > 0 ? '+' : ''}${expValue.toFixed(1)}`}</span>
        ${exp === undefined || exp === '' ? '' : `<button class="btn btn-sm btn-ghost" data-action="env:clear" data-key="LARP_EXPOSURE">Auto</button>`}
      </div>`,
    )}
    ${fieldRow('Dark title bar', 'Controls the native Windows caption colour.', envSelect('LARP_DARK_TITLE', [
      ['auto', 'Auto'],
      ['1', 'On'],
      ['0', 'Off'],
    ]))}
  </div>`;

  const streaming = `<div class="card form-card">
    ${cardHead('chart', 'Streaming & memory', 'The settings that stop texture streaming from running out of VRAM')}
    ${fieldRow(
      'Stream budget',
      'Patched into <code>options.ini</code> as <code>stream_budget</code>. Series S: 2500. WaterTarget crash: 2000. Leave empty to keep the profile’s own value.',
      `<div class="control-row"><input class="input w-md" data-bind="${profilePath()}.ini.stream_budget" value="${esc(p.ini?.stream_budget || '')}" placeholder="e.g. 2500" /><span class="input-suffix">MB</span></div>`,
    )}
    ${fieldRow('Pipeline wait budget', 'Caps per-frame graphics pipeline compilation wait so new shaders do not hitch the render thread. 8 is the documented sweet spot.', `<div class="control-row">${envInput('LARP_PIPELINE_WAIT_MS', { placeholder: '8', width: 'w-sm', type: 'number' })}<span class="input-suffix">ms</span></div>`)}
    ${fieldRow('DirectStorage workers', 'Worker threads used for DirectStorage decompression. Leave empty for the larp default.', envInput('LARP_DSTORAGE_WORKERS', { placeholder: 'Auto', width: 'w-sm', type: 'number' }))}
    ${fieldRow('DirectStorage staging', 'Staging buffer in MB. Higher values can smooth loading, at the cost of RAM.', `<div class="control-row">${envInput('LARP_DSTORAGE_STAGING_MB', { placeholder: 'Auto', width: 'w-sm', type: 'number' })}<span class="input-suffix">MB</span></div>`)}
  </div>`;

  const frame = `<div class="card form-card">
    ${cardHead('sparkles', 'Frame generation & extras', 'Optional switches that change how the title renders')}
    ${toggleEnv('MFG unlocker', 'LARP_MFG_UNLOCKER', 'Attempts to unlock DLSS Frame Generation / Multi-Frame Gen on RTX 30-series cards. Experimental.')}
    ${fieldRow('FG HUD-less capture', 'The HUD-less capture path can be disabled with the documented kill switch.', envSelect('LARP_FG_HUDLESS', [['0', 'Disabled (0)']], 'Default'))}
    ${fieldRow('Leave-out shaders', 'Comma-separated shader hashes to skip. Also useful for AMD workarounds.', envInput('LARP_LEAVE_OUT', { placeholder: 'hash1,hash2', width: 'w-lg' }))}
    ${fieldRow('Trainer hold', 'Keeps the Z-ROX controller hold active for the built-in trainer.', toggleSwitchRaw('LARP_TRAINER'))}
  </div>`;

  const heap = `<div class="card">
    ${cardHead('zap', 'NVIDIA shader heap', 'Runs larp.exe nv-profile --mb without Profile Inspector')}
    <div class="tool-stat"><strong>${rec?.heapMb || (hw?.ok ? 'N/A' : '—')}</strong><span>${rec?.heapMb ? `MB recommended for ${hw?.primaryGpu ? esc(truncate(hw.primaryGpu.name, 24)) : 'your GPU'}` : 'NVIDIA-only tool'}</span></div>
    <div class="tool-actions mt-16">
      <button class="btn btn-sm btn-secondary" data-action="heap:run" data-mb="1024" ${state.busy.has('heap') ? 'disabled' : ''}>Set 1024 MB</button>
      <button class="btn btn-sm btn-secondary" data-action="heap:run" data-mb="2048" ${state.busy.has('heap') ? 'disabled' : ''}>Set 2048 MB</button>
      <button class="btn btn-sm btn-ghost" data-action="heap:run" data-mb="custom">Custom…</button>
    </div>
    ${state.heapResult ? `<div class="tool-output">${esc(state.heapResult.output || state.heapResult.error || '')}</div>` : ''}
    <div class="note warn">${icon('shield')} <span>Run the launcher as administrator for the NVAPI write. 8 GB cards should stay on <strong>1024 MB</strong>.</span></div>
  </div>`;

  const preloadCard = `<div class="card form-card span-2">
    ${cardHead('layers', 'Shader preload', 'Runs the title once with LARP_PRELOAD=1 to warm the pipeline cache')}
    ${fieldRow(
      'Preload worker threads',
      'larp\'s background shader/pipeline compiler threads. Default is <code>high</code> (75%). A custom 1–32 can be set in Settings → Advanced variables as <code>LARP_PRELOAD_THREADS</code>.',
      envSelect('LARP_PRELOAD_THREADS', threadOptions, 'Default (high)'),
    )}
    ${fieldRow(
      'Flush wait',
      'Seconds larp waits for the pipeline blob writer before the preload run exits. Passed as <code>LARP_PRELOAD_FLUSH_S</code>.',
      `<div class="control-row"><input class="input w-sm" type="number" min="1" max="120" data-bind="prefs.preloadFlushSeconds" value="${esc(state.config.prefs.preloadFlushSeconds ?? 10)}" /><span class="input-suffix">s</span></div>`,
    )}
    ${togglePref('preloadBeforeLaunch', 'Preload before every launch', 'Runs one preload pass, then starts the game automatically. Skipped on an empty cache because the first normal launch builds the pipeline list.')}
    <div class="inline between wrap" style="margin-top:12px">
      <div class="tool-line">${preloading ? `<span class="spinner"></span> <span>Preload pass running…</span>` : lastPreload ? `${icon(lastPreload.ok ? 'check' : 'alert')} <span>Last pass ${fmtRelative(lastPreload.at)} · ${fmtDuration(lastPreload.durationMs)} · exit ${lastPreload.exitCode ?? '—'}</span>` : `${icon('info')} <span>No preload pass yet.</span>`}</div>
      <div class="tool-actions">
        ${preloading ? `<button class="btn btn-sm btn-danger" data-action="stop">Stop preload</button>` : `<button class="btn btn-sm btn-primary" data-action="preload" ${isRunning() ? 'disabled title="Stop the game session first"' : ''}>${icon('layers', 'icon-sm')} Preload now</button>`}
      </div>
    </div>
    <div class="note info">${icon('info')} <span>The first normal launch writes the initial pipeline list. After that, a preload pass replays it and writes the blobs, so the next start spends less time compiling at the menu. Clear the cache after updating <code>larp.exe</code> or your GPU driver.</span></div>
  </div>`;

  const amdCard = `<div class="card form-card span-2">
    ${cardHead('cpu', 'AMD fork extras', 'Options the iceboerg00/larp-amd launcher exposes in options.ini')}
    ${fieldRow(
      'Shader wave width',
      'Maps to <code>LARP_HOST_MAX_WAVE</code> / <code>wave_lanes</code>. Try 32 on an RX 9000 card whose picture stays black.',
      envSelect('LARP_HOST_MAX_WAVE', [
        ['32', '32 lanes (NVIDIA-style)'],
        ['64', '64 lanes'],
      ], 'From options.ini'),
    )}
    ${fieldRow(
      'Darner mouse & keyboard',
      'Maps to <code>LARP_MNK=1</code> / <code>darner_mouse = on</code>. The mouse turns the camera 1:1; F6 releases it.',
      envSelect('LARP_MNK', [['1', 'On']], 'From options.ini'),
    )}
    ${fieldRow(
      'FSR frame-gen version',
      'Maps to <code>LARP_FSR_FG_VERSION</code> / <code>fsr_fg_version</code>. Pin 3.1 on an RX 9000 card whose frame generation stays black.',
      envSelect('LARP_FSR_FG_VERSION', [
        ['3.1', '3.1'],
        ['4.0', '4.0'],
      ], 'From options.ini'),
    )}
    ${fieldRow(
      'AMD crash fix',
      'Maps to <code>LARP_HEAP_FIRST_LANE</code> / <code>heap_first_lane</code>. Default is on for RX 6000 and off elsewhere.',
      envSelect('LARP_HEAP_FIRST_LANE', [
        ['1', 'On'],
        ['0', 'Off'],
      ], 'From options.ini'),
    )}
    ${fieldRow(
      'GPU crash data',
      'Maps to <code>LARP_D3D12_DRED=1</code> / <code>gpu_debug = on</code>. Enable only while reproducing a device-removed crash.',
      envSelect('LARP_D3D12_DRED', [['1', 'On']], 'From options.ini'),
    )}
    ${fieldRow(
      'Audio gain',
      'Maps to <code>LARP_DSP_GAIN</code> / <code>audio_gain</code>. 0–4, for crackling sound.',
      envInput('LARP_DSP_GAIN', { placeholder: 'default', width: 'w-sm' }),
    )}
    ${fieldRow(
      'Audio reverb',
      'Maps to <code>LARP_DSP_CONVOLVE=0</code> / <code>audio_reverb = off</code>.',
      envSelect('LARP_DSP_CONVOLVE', [['0', 'Off']], 'From options.ini (on)'),
    )}
    ${fieldRow(
      'Byte views',
      'Maps to <code>LARP_BYTE_VIEWS=0</code> / <code>byte_views = off</code>. Diagnostic for 0x887A0005.',
      envSelect('LARP_BYTE_VIEWS', [['0', 'Off']], 'From options.ini'),
    )}
    ${fieldRow(
      'Replacement shaders',
      'Maps to <code>LARP_SHADER_REPLACE=0</code> / <code>shader_replace = off</code>. Diagnostic only.',
      envSelect('LARP_SHADER_REPLACE', [['0', 'Off']], 'From options.ini (on)'),
    )}
    <div class="note info">${icon('info')} <span>Values set here override <code>options.ini</code>. Leave them on <strong>From options.ini</strong> to use the file. They are ignored by the NVIDIA fork.</span></div>
  </div>`;

  return `<header class="page-head">
      <div class="page-head-copy">
        <div class="eyebrow"><span class="status-dot"></span> Performance</div>
        <h1 class="page-title">Tune the layer</h1>
        <p class="page-sub">These values are passed to the game through <span class="mono">LARP_*</span> environment variables for the selected profile. INI values are patched only when the matching file exists.</p>
      </div>
      <div class="page-actions">
        ${profileSwitch}
        <button class="btn btn-ghost" data-action="perf:reset">${icon('refresh', 'icon-sm')} Reset profile</button>
      </div>
    </header>
    <div class="note info">${icon('info')} <span><strong>${esc(p.label)}</strong> — ${esc(p.blurb)}. Changes save automatically. Toggles write <code>1</code>/<code>0</code>; clear a variable in Settings → Advanced variables to fall back to the larp default.</span></div>
    ${
      p.mode === 'script'
        ? `<div class="note warn">${icon('alert')} <span><strong>This profile uses the stock launch script.</strong> <code>launch.ps1</code> removes every inherited <code>LARP_*</code> value, so the settings below and shader preload do not reach the game. Switch to <strong>Direct larp.exe</strong> in Settings → Launch profiles.</span></div>`
        : ''
    }
    <div class="form-grid mt-16">
      ${display}
      ${streaming}
      ${frame}
      ${heap}
      ${preloadCard}
      ${amdCard}
    </div>
    ${rec?.notes?.length ? `<div class="card mt-16">
      ${cardHead('cpu', 'Advisor for this machine', 'Generated from your detected hardware')}
      <div class="advice-list">${rec.notes.map((note) => `<div class="advice-item">${esc(note)}</div>`).join('')}</div>
    </div>` : ''}`;
}

function toggleSwitchRaw(key) {
  const checked = profile().env?.[key] === '1';
  return `<label class="switch">
    <input type="checkbox" data-kind="toggle" data-bind="${profilePath()}.env.${key}" data-on="1" data-off="0" ${checked ? 'checked' : ''} aria-label="Toggle ${esc(key)}" />
    <span class="track"></span>
  </label>`;
}

/* ---------------------------------------------------------------
   input
--------------------------------------------------------------- */

function renderInput() {
  const p = profile();
  const lb = p.env?.LARP_DS_LIGHTBAR || '';
  const isHex = /^#?[0-9a-f]{6}$/i.test(lb);
  const color = isHex ? (lb.startsWith('#') ? lb : `#${lb}`) : '#5fe3cf';
  const controlsExists = state.validation?.structure?.controlsIni;

  const controls = `<div class="card form-card">
    ${cardHead('keyboard', 'Keyboard, mouse & controller', 'Raw Input mouse look, button prompts and UI language')}
    ${fieldRow('Controls mode', 'Auto lets larp choose. mnk forces mouse and keyboard capture; pad forces controller only.', envSelect('LARP_CONTROLS', [
      ['auto', 'Auto'],
      ['mnk', 'Mouse + keyboard'],
      ['pad', 'Controller only'],
    ]))}
    ${fieldRow('Button prompts', 'Changes the on-screen glyphs to match your input device.', envSelect('LARP_PROMPTS', [
      ['auto', 'Auto'],
      ['playstation', 'PlayStation'],
      ['keys', 'PC keyboard'],
      ['xbox', 'Xbox'],
    ]))}
    ${fieldRow('UI language', 'Localises the overlay. Auto follows your Windows display language.', envSelect('LARP_LANGUAGE', [
      ['en', 'English'],
      ['de', 'Deutsch'],
      ['fr', 'Français'],
      ['es', 'Español'],
      ['pl', 'Polski'],
      ['pt-BR', 'Português (Brasil)'],
      ['tr', 'Türkçe'],
      ['zh-CN', '简体中文'],
      ['zh-TW', '繁體中文'],
    ]))}
    <div class="note">${icon('info')} <span>Close <strong>Steam</strong> and <strong>DS4Windows</strong> before launching — they can hijack the controller. Input is held until shader compilation reaches 100%.</span></div>
  </div>`;

  const dualsense = `<div class="card form-card">
    ${cardHead('gamepad', 'DualSense & DualShock 4', 'Native HID over USB or Bluetooth')}
    ${fieldRow(
      'Lightbar colour',
      'Enable a fixed colour or turn the lightbar off. Auto leaves the game in control.',
      `<div class="control-row">
        <label class="switch">
          <input type="checkbox" data-kind="ds-lightbar" data-key="LARP_DS_LIGHTBAR" ${isHex ? 'checked' : ''} aria-label="Force lightbar colour" />
          <span class="track"></span>
        </label>
        <input type="color" value="${color}" data-kind="ds-color" data-key="LARP_DS_LIGHTBAR" aria-label="Lightbar colour" />
        <button class="btn btn-sm btn-ghost" data-action="ds:off">Off</button>
        <button class="btn btn-sm btn-ghost" data-action="env:clear" data-key="LARP_DS_LIGHTBAR">Auto</button>
      </div>`,
    )}
    ${toggleEnv('Adaptive triggers', 'LARP_DS_TRIGGERS', 'Enables DualSense adaptive trigger effects where the game supports them.')}
    ${toggleEnv('Trigger rumble', 'LARP_DS_TRIGGER_RUMBLE', 'Adds separate rumble on the adaptive trigger motors.')}
    <div class="note">${icon('info')} <span>For Bluetooth, pair the controller in Windows first. USB is more reliable for rumble and adaptive triggers.</span></div>
  </div>`;

  const trainer = `<div class="card form-card">
    ${cardHead('flask', 'Trainer & mods', 'Built-in DLL/ASI loader and the Z-ROX controller hold')}
    ${toggleEnv('Trainer hold', 'LARP_TRAINER', 'Keeps the Z-ROX controller hold active. Only enable if you use the built-in trainer.')}
    ${fieldRow(
      'Mods folder',
      'Drop .dll or .asi files into <code>mods\\</code>, then enable them in the manager. Disabled mods move to <code>mods-disabled\\</code>.',
      `<div class="control-row">
        <button class="btn btn-sm btn-secondary" data-action="mods:manage">${icon('layers', 'icon-sm')} Manage mods</button>
        <button class="btn btn-sm btn-ghost" data-action="setup:open" data-kind="mods">Open folder</button>
      </div>`,
    )}
    <div class="card-foot"><span>${state.mods ? `${state.mods.enabled.length} enabled · ${state.mods.disabled.length} disabled` : 'Scanning mods…'}</span></div>
  </div>`;

  const controlsIni = `<div class="card">
    ${cardHead('file', 'controls.ini', 'Custom key bindings and mouse sensitivity')}
    <div class="inline between wrap">
      <div>
        <div class="kv-label">Status</div>
        <div class="kv-value">${controlsExists ? 'Custom bindings detected' : 'Optional — using defaults'}</div>
      </div>
      ${controlsExists ? badge('ok', 'Present') : badge('', 'Not created')}
    </div>
    <div class="card-foot">
      <button class="btn btn-sm btn-secondary" data-action="ini:open">${icon('edit', 'icon-sm')} Open INI editor</button>
      <button class="btn btn-sm btn-ghost" data-action="setup:open" data-kind="launcher">${icon('folder', 'icon-sm')} Larp folder</button>
    </div>
  </div>`;

  return `<header class="page-head">
      <div class="page-head-copy">
        <div class="eyebrow"><span class="status-dot"></span> Input &amp; audio</div>
        <h1 class="page-title">Feel &amp; language</h1>
        <p class="page-sub">Raw Input mouse look, native DualSense HID, prompts and overlay localisation. Everything is applied to the <strong>${esc(p.label)}</strong> profile.</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-secondary" data-action="ini:open">${icon('file', 'icon-sm')} INI editor</button>
      </div>
    </header>
    <div class="form-grid">
      ${controls}
      ${dualsense}
      ${trainer}
      ${controlsIni}
    </div>`;
}

/* ---------------------------------------------------------------
   tools
--------------------------------------------------------------- */

function toolCacheCard() {
  const cache = state.cache;
  const body = cache
    ? cache.exists
      ? `<div class="tool-stat"><strong>${fmtBytes(cache.bytes)}</strong><span>${(cache.files || 0).toLocaleString()} file${cache.files === 1 ? '' : 's'}</span></div>
         <div class="tool-line">${icon('folder', 'icon-sm')} <span class="mono">${esc(truncate(cache.path || 'cache', 38))}</span></div>`
      : `<div class="tool-stat"><strong>Empty</strong><span>cache folder</span></div>
         <div class="tool-line">${icon('info', 'icon-sm')} <span>Created automatically on first launch.</span></div>`
    : `<div class="skeleton" style="height:44px"></div>`;
  return `<div class="card tool-card">
    ${cardHead('disk', 'Shader cache', 'Stale DXIL breaks AMD builds — clear after updates')}
    <div class="tool-body">${body}</div>
    <div class="tool-actions">
      <button class="btn btn-sm btn-danger" data-action="cache:clear" ${!cache?.exists ? 'disabled' : ''}>${icon('trash', 'icon-sm')} Clear cache</button>
      <button class="btn btn-sm btn-ghost" data-action="cache:refresh">${icon('refresh', 'icon-sm')} Rescan</button>
    </div>
  </div>`;
}

function toolHeapCard() {
  const hw = state.hardware;
  const rec = hw?.recommendation;
  return `<div class="card tool-card">
    ${cardHead('zap', 'NVIDIA shader heap', 'Fix 0x887A0005 device-removed crashes')}
    <div class="tool-body">
      <div class="tool-stat"><strong>${rec?.heapMb || (hw?.ok ? 'N/A' : '—')}</strong><span>${rec?.heapMb ? 'MB recommended' : hw?.ok ? 'no NVIDIA heap on this GPU' : 'GPU not scanned'}</span></div>
      <div class="tool-line">${icon('chip', 'icon-sm')} <span>${hw?.primaryGpu ? esc(truncate(hw.primaryGpu.name, 30)) : 'GPU not scanned'}</span></div>
      ${state.heapResult ? `<div class="tool-output">${esc(state.heapResult.output || state.heapResult.error || '')}</div>` : ''}
    </div>
    <div class="tool-actions">
      <button class="btn btn-sm btn-secondary" data-action="heap:run" data-mb="1024" ${state.busy.has('heap') ? 'disabled' : ''}>1024 MB</button>
      <button class="btn btn-sm btn-secondary" data-action="heap:run" data-mb="2048" ${state.busy.has('heap') ? 'disabled' : ''}>2048 MB</button>
      <button class="btn btn-sm btn-ghost" data-action="heap:run" data-mb="custom">Custom…</button>
    </div>
  </div>`;
}

function toolPackCard() {
  const res = state.packResult;
  return `<div class="card tool-card">
    ${cardHead('package', 'Log packager', 'Sanitised archive for bug reports')}
    <div class="tool-body">
      ${
        res
          ? `<div class="tool-line">${icon(res.ok ? 'check' : 'alert', 'icon-sm')} <span>${res.ok ? 'Archive created' : 'Packaging failed'}</span></div>
             ${res.archive ? `<div class="tool-line mono">${esc(truncate(res.archive.name, 40))} · ${fmtBytes(res.archive.size)}</div>` : ''}
             ${res.output ? `<div class="tool-output">${esc(res.output)}</div>` : ''}`
          : `<div class="tool-line">${icon('shield', 'icon-sm')} <span>Your Windows username is stripped automatically by <code>larp zip-logs</code>.</span></div>
             <div class="tool-line">${icon('clock', 'icon-sm')} <span>Runs the bundled larp.exe — may take a few seconds.</span></div>`
      }
    </div>
    <div class="tool-actions">
      <button class="btn btn-sm btn-secondary" data-action="logs:pack" ${state.busy.has('pack') ? 'disabled' : ''}>${state.busy.has('pack') ? '<span class="spinner"></span>' : icon('package', 'icon-sm')} Pack logs</button>
      ${res?.archive ? `<button class="btn btn-sm btn-ghost" data-action="show:file" data-path="${esc(res.archive.path)}">Show archive</button>` : `<button class="btn btn-sm btn-ghost" data-action="setup:open" data-kind="logs">Open logs</button>`}
      <button class="btn btn-sm btn-ghost" data-action="open:external" data-url="https://github.com/gamingwithhomie/larp/issues">${icon('external', 'icon-sm')} Issues</button>
    </div>
  </div>`;
}

function toolBackupCard() {
  const backups = state.backups;
  const last = backups?.[0];
  return `<div class="card tool-card">
    ${cardHead('save', 'Save backups', 'saves\\ and storage\\ zipped with a timestamp')}
    <div class="tool-body">
      ${
        last
          ? `<div class="tool-stat"><strong>${backups.length}</strong><span>archive${backups.length === 1 ? '' : 's'}</span></div>
             <div class="tool-line">${icon('clock', 'icon-sm')} <span>Latest ${fmtRelative(last.modified)} · ${fmtBytes(last.size)}</span></div>`
          : backups
            ? `<div class="tool-line">${icon('info', 'icon-sm')} <span>No backups yet. Create one before migrating saves.</span></div>`
            : `<div class="skeleton" style="height:44px"></div>`
      }
    </div>
    <div class="tool-actions">
      <button class="btn btn-sm btn-primary" data-action="backup:now" ${state.busy.has('backup') ? 'disabled' : ''}>${state.busy.has('backup') ? '<span class="spinner"></span>' : icon('save', 'icon-sm')} Back up now</button>
      <button class="btn btn-sm btn-secondary" data-action="backup:manage">Manage</button>
    </div>
  </div>`;
}

function toolModsCard() {
  const mods = state.mods;
  return `<div class="card tool-card">
    ${cardHead('layers', 'Mods loader', 'Built-in DLL / ASI loader')}
    <div class="tool-body">
      ${
        mods
          ? `<div class="tool-stat"><strong>${mods.enabled.length}</strong><span>enabled</span></div>
             <div class="tool-line">${icon('minus', 'icon-sm')} <span>${mods.disabled.length} disabled · mods-disabled\\</span></div>
             <div class="tool-line">${icon('folder', 'icon-sm')} <span class="mono">${esc(truncate(mods.modsDir || 'mods', 36))}</span></div>`
          : `<div class="skeleton" style="height:44px"></div>`
      }
    </div>
    <div class="tool-actions">
      <button class="btn btn-sm btn-secondary" data-action="mods:manage">${icon('settings', 'icon-sm')} Manage</button>
      <button class="btn btn-sm btn-ghost" data-action="setup:open" data-kind="mods">Open folder</button>
    </div>
  </div>`;
}

function toolIniCard() {
  return `<div class="card tool-card">
    ${cardHead('file', 'INI editor', 'options.ini, settings.ini, controls.ini and more')}
    <div class="tool-body">
      <div class="tool-line">${icon('edit', 'icon-sm')} <span>Backups are written automatically before every save.</span></div>
      <div class="tool-line">${icon('shield', 'icon-sm')} <span>Only files inside the launcher folder can be edited.</span></div>
    </div>
    <div class="tool-actions">
      <button class="btn btn-sm btn-secondary" data-action="ini:open">${icon('edit', 'icon-sm')} Open editor</button>
      <button class="btn btn-sm btn-ghost" data-action="setup:open" data-kind="launcher">Larp folder</button>
    </div>
  </div>`;
}

function toolUpdateCard() {
  const update = state.update;
  const busy = state.busy.has('update');
  let body = `<div class="tool-line">${icon('globe', 'icon-sm')} <span>Checks the community fork on GitHub.</span></div>`;
  if (update?.ok) {
    body = `<div class="inline wrap"><span class="update-tag">${esc(update.tag || 'latest')}</span>${update.prerelease ? badge('warn', 'Pre-release') : badge('ok', 'Stable')}</div>
      <div class="tool-line mt-16">${icon('clock', 'icon-sm')} <span>Published ${fmtRelative(update.publishedAt)}</span></div>
      <div class="tool-line">${icon('package', 'icon-sm')} <span>${update.assets.length} downloadable asset${update.assets.length === 1 ? '' : 's'}</span></div>`;
  } else if (update && !update.ok) {
    body = `<div class="tool-line">${icon('alert', 'icon-sm')} <span>${esc(update.error || 'Could not reach GitHub.')}</span></div>`;
  }
  return `<div class="card tool-card">
    ${cardHead('download', 'Release check', 'Latest larp.exe and FULL packages')}
    <div class="tool-body">${busy ? `<div class="skeleton" style="height:44px"></div>` : body}</div>
    <div class="tool-actions">
      <button class="btn btn-sm btn-secondary" data-action="update:check" ${busy ? 'disabled' : ''}>${busy ? '<span class="spinner"></span>' : icon('refresh', 'icon-sm')} Check now</button>
      <button class="btn btn-sm btn-ghost" data-action="open:external" data-url="https://github.com/gamingwithhomie/larp/releases/latest">${icon('external', 'icon-sm')} Open releases</button>
    </div>
  </div>`;
}

function toolExitCard() {
  const r = state.exitResult;
  return `<div class="card tool-card">
    ${cardHead('bug', 'Exit-code doctor', 'Decode crashes and apply the documented fix')}
    <div class="tool-body">
      <div class="exit-form">
        <input class="input" id="exitCodeInput" placeholder="e.g. -1073741819 or 0xC0000005" value="${esc(state.exitInput || '')}" />
        <button class="btn btn-sm btn-secondary" data-action="exit:diagnose">Diagnose</button>
      </div>
      ${
        r
          ? `<div class="tool-result ${r.title === 'Clean exit' ? 'ok' : 'err'}">
               <strong>${esc(r.title)}</strong>
               <div class="mono" style="margin-top:3px">${esc(r.hex)} · ${esc(r.code)}</div>
               <div class="advice-list" style="margin-top:8px">${(r.fixes || []).map((fix) => `<div class="advice-item">${esc(fix)}</div>`).join('')}</div>
             </div>`
          : `<div class="tool-line">${icon('info', 'icon-sm')} <span>Paste the code from the launcher, crashes.log or a bug report.</span></div>`
      }
    </div>
  </div>`;
}

function toolAdvisorCard() {
  const hw = state.hardware;
  const rec = hw?.recommendation;
  return `<div class="card tool-card">
    ${cardHead('cpu', 'System advisor', 'Hardware scan and a profile recommendation')}
    <div class="tool-body">
      ${
        hw?.ok
          ? `<div class="tool-stat"><strong>${esc(hw.recommendation.profile === 'series-x' ? 'Series X' : 'Series S')}</strong><span>profile suggested</span></div>
             <div class="tool-line">${icon('monitor', 'icon-sm')} <span>${esc(truncate(hw.primaryGpu?.name || 'GPU unknown', 32))}${hw.primaryGpu?.vramGB ? ` · ${hw.primaryGpu.vramGB} GB` : ''}</span></div>
             <div class="tool-line">${icon('cpu', 'icon-sm')} <span>${esc(truncate(hw.cpu.name, 34))} · ${hw.ram.totalGB} GB RAM</span></div>
             ${rec?.notes?.length ? `<div class="advice-list" style="margin-top:7px">${rec.notes.slice(0, 2).map((note) => `<div class="advice-item">${esc(note)}</div>`).join('')}</div>` : ''}`
          : hw && hw.ok === false
            ? `<div class="tool-line">${icon('alert', 'icon-sm')} <span>${esc(hw.error || 'Hardware scan failed.')}</span></div>`
            : `<div class="tool-line">${icon('refresh', 'icon-sm')} <span>Scanning hardware…</span></div>`
      }
    </div>
    <div class="tool-actions">
      <button class="btn btn-sm btn-secondary" data-action="hardware:refresh" ${state.busy.has('hardware') ? 'disabled' : ''}>${state.busy.has('hardware') ? '<span class="spinner"></span>' : icon('refresh', 'icon-sm')} Rescan</button>
      <button class="btn btn-sm btn-ghost" data-action="windows:graphics">${icon('monitor', 'icon-sm')} Graphics settings</button>
    </div>
  </div>`;
}

function toolFoldersCard() {
  const can = state.validation?.paths;
  return `<div class="card tool-card">
    ${cardHead('folderOpen', 'Folders', 'Jump to the places that matter')}
    <div class="tool-body">
      <div class="tool-actions">
        <button class="btn btn-sm btn-secondary" data-action="folder:open" data-kind="launcher" ${!can?.root ? 'disabled' : ''}>Launcher</button>
        <button class="btn btn-sm btn-secondary" data-action="folder:open" data-kind="game" ${!can?.gameRoot ? 'disabled' : ''}>Game</button>
        <button class="btn btn-sm btn-secondary" data-action="folder:open" data-kind="logs" ${!can?.root ? 'disabled' : ''}>Logs</button>
        <button class="btn btn-sm btn-secondary" data-action="folder:open" data-kind="cache" ${!can?.root ? 'disabled' : ''}>Cache</button>
        <button class="btn btn-sm btn-secondary" data-action="folder:open" data-kind="mods" ${!can?.root ? 'disabled' : ''}>Mods</button>
      </div>
      <div class="tool-line mt-16">${icon('settings', 'icon-sm')} <button class="link-btn" data-action="folder:open" data-kind="config">Open launcher config folder</button></div>
      <div class="tool-line">${icon('save', 'icon-sm')} <button class="link-btn" data-action="folder:open" data-kind="backups">Open backup archive folder</button></div>
    </div>
  </div>`;
}

function toolSessionCard() {
  const running = isRunning();
  const preloading = running && state.status?.purpose === 'preload';
  const lines = state.status?.lastLines || [];
  const last = lines.slice(-3);
  return `<div class="card tool-card">
    ${cardHead('terminal', preloading ? 'Preload live' : running ? 'Session live' : 'Last session output', 'Captured from the launch process')}
    <div class="tool-body">
      ${
        last.length
          ? `<div class="tool-output" style="max-height:104px">${last.map((line) => esc(line.line)).join('\n')}</div>`
          : `<div class="tool-line">${icon('info', 'icon-sm')} <span>No output captured yet.</span></div>`
      }
    </div>
    <div class="tool-actions">
      <button class="btn btn-sm btn-secondary" data-action="nav" data-page="logs">${icon('terminal', 'icon-sm')} Open logs</button>
      ${running ? `<button class="btn btn-sm btn-danger" data-action="stop">${preloading ? 'Stop preload' : 'Stop'}</button>` : ''}
    </div>
  </div>`;
}

function toolPreloadCard() {
  const last = state.config.lastPreload;
  const running = isRunning();
  const preloading = running && state.status?.purpose === 'preload';
  const cache = state.cache;
  const lines = (state.status?.lastLines || []).slice(-5).map((line) => line.line).join('\n');
  return `<div class="card tool-card">
    ${cardHead('layers', 'Shader preloader', 'Runs LARP_PRELOAD=1 so the next start compiles less')}
    <div class="tool-body">
      <div class="tool-stat"><strong>${cache ? fmtBytes(cache.bytes) : '—'}</strong><span>${cache ? `${(cache.files || 0).toLocaleString()} file${cache.files === 1 ? '' : 's'} in cache` : 'cache not scanned'}</span></div>
      <div class="tool-line">${preloading ? `<span class="spinner"></span> <span>Preload pass running…</span>` : last ? `${icon(last.ok ? 'check' : 'alert', 'icon-sm')} <span>${last.ok ? 'Last pass completed' : 'Last pass failed'} · ${fmtRelative(last.at)} · ${fmtDuration(last.durationMs)}</span>` : `${icon('info', 'icon-sm')} <span>Run one normal launch first to build the pipeline list.</span>`}</div>
      ${preloading && lines ? `<div class="tool-output" id="preloadOut">${esc(lines)}</div>` : ''}
      <label class="inline between" style="margin-top:10px;gap:10px;cursor:pointer">
        <span class="field-help" style="margin:0">Preload before launch</span>
        <span class="switch"><input type="checkbox" data-kind="bool" data-bind="prefs.preloadBeforeLaunch" ${state.config.prefs.preloadBeforeLaunch ? 'checked' : ''} aria-label="Preload before launch" /><span class="track"></span></span>
      </label>
    </div>
    <div class="tool-actions">
      ${preloading ? `<button class="btn btn-sm btn-danger" data-action="stop">${icon('stop', 'icon-sm')} Stop</button>` : `<button class="btn btn-sm btn-primary" data-action="preload" ${running ? 'disabled title="Stop the game session first"' : ''}>${icon('layers', 'icon-sm')} Preload now</button>`}
      <button class="btn btn-sm btn-ghost" data-action="nav" data-page="performance">Settings</button>
    </div>
  </div>`;
}

function renderTools() {
  return `<header class="page-head">
      <div class="page-head-copy">
        <div class="eyebrow"><span class="status-dot"></span> Tools</div>
        <h1 class="page-title">Maintenance bay</h1>
        <p class="page-sub">Cache, shader heap, saves, mods, INI files, updates and a crash decoder — all in one place.</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-secondary" data-action="tools:refresh">${icon('refresh', 'icon-sm')} Refresh all</button>
        <button class="btn btn-ghost" data-action="folder:open" data-kind="launcher" ${!state.validation?.paths?.root ? 'disabled' : ''}>${icon('folder', 'icon-sm')} Larp folder</button>
      </div>
    </header>
    <div class="tools-grid">
      ${toolCacheCard()}
      ${toolPreloadCard()}
      ${toolHeapCard()}
      ${toolPackCard()}
      ${toolBackupCard()}
      ${toolModsCard()}
      ${toolIniCard()}
      ${toolUpdateCard()}
      ${toolExitCard()}
      ${toolAdvisorCard()}
      ${toolFoldersCard()}
      ${toolSessionCard()}
    </div>`;
}

/* ---------------------------------------------------------------
   logs
--------------------------------------------------------------- */

function logViewerText() {
  if (state.logs.active === 'session') {
    return (state.status?.lastLines || []).map((line) => line.line).join('\n');
  }
  return state.logs.text || '';
}

function sessionLogHtml() {
  const lines = state.status?.lastLines || [];
  if (!lines.length) return '<span class="log-line info">No session output captured yet. Launch the game to stream stdout and stderr here.</span>';
  return lines
    .map((line) => `<span class="log-line ${line.stream === 'err' ? 'err' : line.stream === 'info' ? 'info' : ''}">${esc(line.line)}</span>`)
    .join('');
}

function renderLogBodyHtml() {
  if (state.logs.active === 'session') return sessionLogHtml();
  const text = state.logs.text;
  return text ? esc(text) : '<span class="log-line info">This log is empty.</span>';
}

function renderLogs() {
  const files = state.logs.files;
  const active = state.logs.active;
  const listItems = [
    `<button class="log-item ${active === 'session' ? 'active' : ''}" data-action="log:select" data-path="session">
      <strong>This launcher session</strong>
      <span>${isRunning() ? 'live · stdout + stderr' : `${(state.status?.lastLines || []).length} captured line${(state.status?.lastLines || []).length === 1 ? '' : 's'}`}</span>
    </button>`,
    ...files.map(
      (file) => `<button class="log-item ${active === file.path ? 'active' : ''}" data-action="log:select" data-path="${esc(file.path)}">
        <strong>${esc(file.name)}</strong>
        <span>${fmtBytes(file.size)} · ${fmtRelative(file.modified)}</span>
      </button>`,
    ),
  ].join('');

  const meta = state.logs.meta;
  const activeFile = files.find((f) => f.path === active);
  const title = active === 'session' ? 'session · live output' : activeFile?.name || active || 'log';

  return `<header class="page-head">
      <div class="page-head-copy">
        <div class="eyebrow"><span class="status-dot"></span> Logs</div>
        <h1 class="page-title">Session &amp; crash logs</h1>
        <p class="page-sub">Stream the launcher output, read crash files, and package a sanitised archive for a bug report.</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-secondary" data-action="logs:pack" ${state.busy.has('pack') ? 'disabled' : ''}>${state.busy.has('pack') ? '<span class="spinner"></span>' : icon('package', 'icon-sm')} Pack logs</button>
        <button class="btn btn-ghost" data-action="setup:open" data-kind="logs">${icon('folderOpen', 'icon-sm')} Open folder</button>
      </div>
    </header>
    <div class="logs-layout">
      <aside class="card log-side">
        <div class="log-side-head">
          <strong>Sources</strong>
          <button class="btn btn-icon btn-sm btn-ghost" data-action="logs:refresh" title="Refresh">${icon('refresh', 'icon-sm')}</button>
        </div>
        <div class="log-list">${listItems}</div>
        <div class="card-foot" style="margin-top:auto">
          <span>${files.length} file${files.length === 1 ? '' : 's'} in logs\\</span>
        </div>
      </aside>
      <section class="card log-pane">
        <div class="log-toolbar">
          ${icon(active === 'session' ? 'terminal' : 'file', 'icon-sm')}
          <span class="log-title">${esc(title)}</span>
          <button class="btn btn-icon btn-sm btn-ghost" data-action="log:copy" title="Copy visible log">${icon('copy', 'icon-sm')}</button>
          ${active !== 'session' && activeFile ? `<button class="btn btn-icon btn-sm btn-ghost" data-action="show:file" data-path="${esc(active)}" title="Show in folder">${icon('external', 'icon-sm')}</button>` : ''}
        </div>
        <pre class="log-body" id="logBody">${renderLogBodyHtml()}</pre>
        <div class="log-foot">
          ${active === 'session' ? `<span>${isRunning() ? 'Streaming live' : 'Session finished'}</span>` : `<span>${meta ? `${fmtBytes(meta.size)}${meta.truncated ? ' · showing tail' : ''}` : ''}</span>`}
          ${active !== 'session' ? `<label class="inline" style="margin-left:auto;gap:7px;color:var(--muted)"><span>Tail</span><span class="switch"><input type="checkbox" data-kind="log-tail" ${state.logs.tail ? 'checked' : ''} aria-label="Tail log" /><span class="track"></span></span></label>` : '<span style="margin-left:auto">auto-scrolls on new output</span>'}
        </div>
      </section>
    </div>`;
}

function updateLogBody() {
  const body = document.getElementById('logBody');
  if (!body) return;
  const stick = body.scrollHeight - body.scrollTop - body.clientHeight < 120;
  if (state.logs.active === 'session') body.innerHTML = sessionLogHtml();
  else body.textContent = state.logs.text || 'This log is empty.';
  if (stick) body.scrollTop = body.scrollHeight;
}

function ensureLogTimer() {
  clearInterval(state.logTimer);
  state.logTimer = null;
  if (state.page !== 'logs' || !state.logs.tail || state.logs.active === 'session') return;
  state.logTimer = setInterval(async () => {
    if (state.page !== 'logs') return;
    const path = state.logs.active;
    if (!path || path === 'session') return;
    try {
      const result = await api.tools.logRead(path);
      if (!result?.ok || state.logs.active !== path || state.page !== 'logs') return;
      state.logs.text = result.text || '';
      state.logs.meta = { size: result.size, truncated: result.truncated, modified: result.modified };
      updateLogBody();
    } catch {
      /* ignore */
    }
  }, 1600);
}

/* ---------------------------------------------------------------
   settings
--------------------------------------------------------------- */

function renderSettings() {
  const prefs = state.config.prefs;
  const info = state.appInfo;
  const p = profile();
  const envEntries = Object.entries(p.env || {}).sort(([a], [b]) => a.localeCompare(b));

  const appearance = `<div class="card form-card">
    ${cardHead('palette', 'Appearance', 'Accent, motion and the first page you see')}
    ${fieldRow(
      'Accent colour',
      'Applies instantly across the launcher.',
      `<div class="swatches">${ACCENTS.map(
        (name) => `<button class="swatch ${name} ${prefs.accent === name ? 'active' : ''}" data-action="accent" data-value="${name}" title="${name}" aria-label="${name}"></button>`,
      ).join('')}</div>`,
    )}
    ${togglePref('reduceMotion', 'Reduce motion', 'Disables background orbits, floats and page transitions.')}
    ${fieldRow(
      'Start page',
      'Where the launcher opens next time.',
      `<select class="select" data-bind="prefs.startPage">
        ${optionsHtml(
          [
            ['overview', 'Overview'],
            ['setup', 'Setup & paths'],
            ['performance', 'Performance'],
            ['input', 'Input & audio'],
            ['tools', 'Tools'],
            ['logs', 'Logs'],
            ['settings', 'Settings'],
          ],
          prefs.startPage,
        )}
      </select>`,
    )}
  </div>`;

  const behaviour = `<div class="card form-card">
    ${cardHead('shield', 'Behaviour', 'How the launcher handles launches and closing')}
    ${togglePref('confirmDangerous', 'Confirm destructive actions', 'Asks before clearing cache, restoring saves or resetting settings.')}
    ${togglePref('patchIni', 'Patch INI files on launch', 'Writes stream_budget to options.ini and resolution to settings.ini when those values are set and the files exist. Backups are kept.')}
    ${togglePref('autoValidate', 'Re-check after each launch', 'Refreshes the readiness checks when a game session ends.')}
    ${togglePref('autoCheckUpdates', 'Check releases on Tools', 'Queries GitHub for the latest community build when Tools opens.')}
    ${togglePref('preloadBeforeLaunch', 'Preload shaders before launch', 'Runs one LARP_PRELOAD pass, then starts the game. Skipped on a fresh cache.')}
    ${togglePref('closeToTray', 'Close to tray', 'Closing the window keeps the launcher and game session alive in the tray.')}
    ${fieldRow(
      'Default profile',
      'Used by the tray menu and the next launch.',
      `<select class="select" data-bind="prefs.defaultProfile" data-kind="active-profile" data-rerender="1">
        ${optionsHtml(
          Object.entries(state.config.profiles).map(([id, value]) => [id, value.label]),
          state.config.activeProfile,
        )}
      </select>`,
    )}
  </div>`;

  const profiles = `<div class="card">
    ${cardHead('layers', 'Launch profiles', 'Each profile carries its own environment and INI values')}
    <div class="profile-rows">
      ${Object.entries(state.config.profiles)
        .map(
          ([id, value]) => `<div class="profile-row ${id === state.config.activeProfile ? 'active' : ''}">
            <button class="profile-radio" data-action="setProfile" data-profile="${esc(id)}" aria-label="Use ${esc(value.label)}"></button>
            <div class="profile-row-main">
              <strong>${esc(value.label)}</strong>
              <span>${esc(value.blurb || id)}</span>
            </div>
            <div class="profile-row-controls">
              <select class="select" style="min-width:120px" data-bind="profiles.${esc(id)}.mode" data-rerender="1">
                ${optionsHtml(
                  [
                    ['direct', 'Direct larp.exe (recommended)'],
                    ['script', 'Stock script (legacy)'],
                  ],
                  value.mode,
                )}
              </select>
              ${
                value.mode === 'script'
                  ? `<input class="input w-md" data-bind="profiles.${esc(id)}.script" value="${esc(value.script)}" placeholder="series-x.cmd" aria-label="${esc(value.label)} script" />`
                  : `<span class="badge info">bin\\larp.exe</span>`
              }
            </div>
          </div>`,
        )
        .join('')}
    </div>
    ${
      p.mode === 'script'
        ? `<div class="note warn">${icon('alert')} <span><strong>${esc(p.label)} uses the stock launch script.</strong> <code>launch.ps1</code> deletes every inherited <code>LARP_*</code> variable, so launcher settings and shader preload are ignored. Switch this profile to <strong>Direct larp.exe</strong> unless you specifically need the stock script.</span></div>`
        : ''
    }
    <div class="divider"></div>
    <div class="field" style="border-top:0;padding-top:0">
      <div class="field-info">
        <div class="field-label">Extra launch arguments</div>
        <div class="field-help">One argument per line. Appended to the selected launch script, or passed straight to <code>larp.exe</code> in direct mode.</div>
      </div>
      <div class="field-control" style="width:46%">
        <textarea class="textarea" style="width:100%" data-bind="${profilePath()}.args" data-kind="args" placeholder="--example">${esc((p.args || []).join('\n'))}</textarea>
      </div>
    </div>
  </div>`;

  const env = `<div class="card">
    ${cardHead('terminal', 'Advanced variables', `Extra LARP_* environment variables for ${p.label}`)}
    <div class="env-table">
      ${
        envEntries.length
          ? envEntries
              .map(
                ([key, value]) => `<div class="env-row">
                  <div class="env-key" title="${esc(key)}">${esc(key)}</div>
                  <input class="input" data-bind="${profilePath()}.env.${esc(key)}" data-kind="env" value="${esc(value)}" aria-label="${esc(key)}" />
                  <button class="btn btn-icon btn-sm btn-ghost" data-action="env:remove" data-key="${esc(key)}" title="Remove variable">${icon('trash', 'icon-sm')}</button>
                </div>`,
              )
              .join('')
          : `<div class="empty" style="padding:16px"><span>No custom variables. The larp defaults are used.</span></div>`
      }
    </div>
    <div class="env-add">
      <input class="input" id="envKey" placeholder="LARP_VARIABLE" />
      <input class="input" id="envValue" placeholder="value" />
      <button class="btn btn-sm btn-secondary" data-action="env:add">${icon('plus', 'icon-sm')} Add</button>
    </div>
    <div class="note">${icon('info')} <span>Empty values are omitted. Everything here is passed only to the game process; nothing is written to Windows.</span></div>
  </div>`;

  const about = `<div class="card">
    ${cardHead('shield', 'About Titan Launcher', 'A local front-end for the larp compatibility layer')}
    <div class="about-hero">
      <div class="about-logo">${MARK}</div>
      <div>
        <h3>Titan Launcher</h3>
        <p>Version ${esc(info?.version || '1.0.0')} · ${esc(info?.platform || 'win32')} ${esc(info?.arch || '')}</p>
      </div>
    </div>
    <div class="about-meta">
      <div class="kv"><div class="kv-label">Electron</div><div class="kv-value">${esc(info?.electron || '—')}</div></div>
      <div class="kv"><div class="kv-label">Chromium</div><div class="kv-value">${esc(info?.chrome || '—')}</div></div>
      <div class="kv"><div class="kv-label">Config</div><div class="kv-value mono" style="font-size:10.5px">${esc(truncate(info?.configPath || '', 34))}</div></div>
      <div class="kv"><div class="kv-label">Game session</div><div class="kv-value">${isRunning() ? 'Running' : 'Idle'}</div></div>
    </div>
    <div class="about-links">
      <button class="btn btn-sm btn-secondary" data-action="open:external" data-url="https://github.com/gamingwithhomie/larp">${icon('github', 'icon-sm')} larp project</button>
      <button class="btn btn-sm btn-secondary" data-action="open:external" data-url="https://github.com/gamingwithhomie/larp/tree/main/docs">${icon('book', 'icon-sm')} Documentation</button>
      <button class="btn btn-sm btn-secondary" data-action="open:external" data-url="https://fluxer.gg/AIsq2bg7">${icon('link', 'icon-sm')} Community</button>
      <button class="btn btn-sm btn-ghost" data-action="folder:open" data-kind="config">${icon('folder', 'icon-sm')} Config folder</button>
    </div>
    <div class="card-foot">
      <span>Titan Launcher is not affiliated with the game’s developer or publisher. It ships no game files.</span>
    </div>
    <div class="divider"></div>
    <div class="inline between">
      <div class="field-help">Resetting restores every preference and profile default. Your folder paths are kept.</div>
      <button class="btn btn-sm btn-danger" data-action="settings:reset">${icon('refresh', 'icon-sm')} Reset settings</button>
    </div>
  </div>`;

  return `<header class="page-head">
      <div class="page-head-copy">
        <div class="eyebrow"><span class="status-dot"></span> Settings</div>
        <h1 class="page-title">Launcher preferences</h1>
        <p class="page-sub">Everything saves automatically. The launcher stores its data in your Windows user profile — never inside the Larp package.</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-secondary" data-action="folder:open" data-kind="config">${icon('folder', 'icon-sm')} Config folder</button>
        <button class="btn btn-ghost" data-action="about">${icon('info', 'icon-sm')} About</button>
      </div>
    </header>
    <div class="form-grid">
      ${appearance}
      ${behaviour}
    </div>
    <div class="grid cols-2 mt-16" style="grid-template-columns:minmax(0,1.35fr) minmax(0,1fr)">
      ${profiles}
      ${about}
    </div>
    <div class="mt-16">${env}</div>`;
}

/* ---------------------------------------------------------------
   launch handling
--------------------------------------------------------------- */

function updateRuntime() {
  const running = isRunning();
  if (!running) return;
  const started = state.status?.startedAt ? new Date(state.status.startedAt).getTime() : Date.now();
  const elapsed = Date.now() - started;
  document.querySelectorAll('[data-runtime]').forEach((el) => {
    el.textContent = fmtDuration(elapsed);
  });
}

async function launchGame({ skipPreload = false, profileId = null } = {}) {
  if (isRunning()) {
    stopGame();
    return;
  }
  if (state.busy.has('launch')) return;
  if (!state.validation?.ready) {
    const proceed = await askConfirm({
      title: 'Launch anyway?',
      message: `The launcher found <strong>${state.validation?.failures ?? 'several'} blocking issue(s)</strong> in your setup. The game will most likely fail to start.<br /><br />Fix them in <strong>Setup &amp; paths</strong>, or continue to try it anyway.`,
      confirmLabel: 'Launch anyway',
      danger: false,
    });
    if (!proceed) return;
  }

  const targetProfileId = profileId || state.config.activeProfile;
  if (!skipPreload && state.config.prefs.preloadBeforeLaunch && profile().mode === 'direct') {
    if (!state.cache) await loadCache();
    if ((state.cache?.files || 0) > 0) {
      const started = await startPreload(true, targetProfileId);
      if (started) return;
    }
  }

  state.busy.add('launch');
  updateChrome();
  try {
    const result = await api.launch.start(targetProfileId);
    if (!result?.ok) {
      toast(result?.error || 'The launch failed.', 'err', 'Could not launch');
      render();
      return;
    }
    state.status = result.status;
    const label = state.config.profiles[targetProfileId]?.label || 'Game';
    toast(`${label} is starting. Wait for shader compilation to reach 100%.`, 'ok', 'Launching');
    render();
    if (state.page === 'tools') loadToolsData();
  } finally {
    state.busy.delete('launch');
    updateChrome();
  }
}

async function startPreload(auto = false, profileId = null) {
  if (isRunning()) {
    toast('Stop the current session before preloading shaders.', 'warn');
    return false;
  }
  if (state.busy.has('preload') || state.busy.has('launch')) return false;
  if (!state.validation?.ready) {
    toast('Finish the required setup checks before preloading shaders.', 'warn', 'Setup incomplete');
    return false;
  }

  const targetProfileId = profileId || state.config.activeProfile;
  const targetProfile = state.config.profiles[targetProfileId] || profile();
  if (targetProfile.mode === 'script') {
    const proceed = await askConfirm({
      title: 'Direct mode required for preload',
      message:
        'The stock <code>series-*.cmd</code> / <code>launch.ps1</code> deletes every inherited <code>LARP_*</code> variable, including <code>LARP_PRELOAD</code>. Switch this profile to <strong>Direct larp.exe</strong> and continue?',
      confirmLabel: 'Switch to Direct',
      danger: false,
    });
    if (!proceed) return false;
    targetProfile.mode = 'direct';
    scheduleSave(true);
    render();
  }

  if (!state.cache) await loadCache();
  const cacheReady = (state.cache?.files || 0) > 0;
  if (!cacheReady && !auto) {
    const proceed = await askConfirm({
      title: 'Preload on a cold cache?',
      message:
        'A preload pass replays the pipelines listed by earlier runs. With an empty cache there is no list yet, so the first normal launch has to build it.<br /><br />You can still run the pass now - it may do little or nothing.',
      confirmLabel: 'Preload anyway',
      danger: false,
    });
    if (!proceed) return false;
  }

  state.busy.add('preload');
  state.pendingLaunch = !!auto;
  state.preloadProfileId = targetProfileId;
  try {
    const result = await api.launch.start(targetProfileId, { preload: true });
    if (!result?.ok) {
      state.pendingLaunch = false;
      state.preloadProfileId = null;
      toast(result?.error || 'The preload pass could not start.', 'err', 'Preload failed');
      return false;
    }
    state.status = result.status;
    const label = state.config.profiles[targetProfileId]?.label || 'Game';
    toast(
      auto
        ? `Preloading pipelines for ${label} first. The game will close itself, then launch normally.`
        : 'Preload pass started. The game may open and close itself when the pipeline list is written.',
      'info',
      auto ? 'Preload before launch' : 'Preloading shaders',
    );
    render();
    return true;
  } finally {
    state.busy.delete('preload');
    updateChrome();
  }
}

async function stopGame() {
  if (!isRunning()) return;
  const preloading = state.status?.purpose === 'preload';
  const yes = await askConfirm({
    title: preloading ? 'Stop the shader preload?' : 'Stop the game session?',
    message: preloading
      ? 'The preload pass will exit. Pipeline blobs that were already written stay in the cache; a later preload can finish the job.'
      : 'This terminates the larp process tree, including the game. Unsaved progress will be lost.',
    confirmLabel: preloading ? 'Stop preload' : 'Stop session',
  });
  if (!yes) return;
  await api.launch.stop();
  toast(preloading ? 'Preload stop requested…' : 'Stop requested. The session is closing…', 'info');
}

function handleLaunchEvent(event) {
  if (event?.status) state.status = event.status;

  if (event.type === 'exit' && event.status?.purpose === 'preload') {
    const entry = event.entry;
    if (entry) {
      state.config.lastPreload = entry;
      state.config.preloadHistory = [entry, ...(state.config.preloadHistory || [])].slice(0, 20);
    }
    const pending = state.pendingLaunch;
    const targetProfileId = state.preloadProfileId;
    state.pendingLaunch = false;
    state.preloadProfileId = null;
    const ok = entry?.exitCode === 0;
    if (ok) {
      toast('Pipeline preload finished. The cache is warm for the next launch.', 'ok', 'Preload complete');
    } else if (event.status?.stoppedByUser) {
      toast('Preload stopped. Existing cache entries were kept.', 'info', 'Preload stopped');
    } else {
      const title = event.explanation?.title || `Exit code ${entry?.exitCode ?? 'unknown'}`;
      toast(title, 'err', 'Preload failed');
    }
    render();
    loadCache();
    updateChrome();
    updateRuntime();
    if (pending && ok) {
      setTimeout(() => launchGame({ skipPreload: true, profileId: targetProfileId || undefined }), 700);
    }
    return;
  }

  if (event.type === 'exit') {
    const entry = event.entry;
    if (entry) {
      const history = state.config.history || [];
      if (!history.some((item) => item.endedAt === entry.endedAt)) {
        state.config.history = [entry, ...history].slice(0, 40);
        state.config.lastLaunch = entry;
      }
    }
    if (entry?.quickExit) {
      toast(
        `The game process exited cleanly after only ${fmtDuration(entry.durationMs)}. It probably never reached the menu. Check the launcher log and options.ini; Direct mode no longer needs game-dir.txt.`,
        'err',
        'Session ended immediately',
      );
    } else if (entry?.exitCode === 0) {
      toast('Session closed cleanly.', 'ok', 'Session ended');
    } else if (event.status?.stoppedByUser) {
      toast('Session stopped by request.', 'info', 'Session ended');
    } else {
      const title = event.explanation?.title || `Exit code ${entry?.exitCode ?? 'unknown'}`;
      const fixes = event.explanation?.fixes?.[0];
      toast(fixes ? `${title} — ${fixes}` : title, 'err', 'Session ended with an error');
    }
    render();
    if (state.config.prefs.autoValidate) loadValidation();
    loadCache();
    loadMods();
  }
  if (event.type === 'output' && state.page === 'logs' && state.logs.active === 'session') {
    updateLogBody();
  }
  if (event.type === 'output' && state.page === 'tools' && state.status?.purpose === 'preload') {
    const out = document.getElementById('preloadOut');
    if (out) {
      out.textContent = (state.status?.lastLines || [])
        .slice(-5)
        .map((line) => line.line)
        .join('\n');
    }
  }
  updateChrome();
  updateRuntime();
}

/* ---------------------------------------------------------------
   actions
--------------------------------------------------------------- */

async function validateNow(notify = false) {
  if (state.busy.has('validation')) return;
  const result = await loadValidation();
  if (notify) {
    if (result?.ready) toast('All required checks passed.', 'ok', 'Installation ready');
    else toast(`${result?.failures ?? 0} blocking issue(s) found. Open Setup for details.`, 'warn', 'Check complete');
  }
  render();
}

async function pickFolderFor(kind) {
  const isLauncher = kind === 'launcher';
  const folder = await api.dialog.pickFolder({
    title: isLauncher ? 'Select the Larp launcher folder' : 'Select the game folder',
    defaultPath: isLauncher ? state.config.launcherRoot || state.config.gameRoot : state.config.gameRoot,
    buttonLabel: 'Use this folder',
  });
  if (!folder) return;

  if (isLauncher) {
    const detected = await api.install.autoDetect(folder);
    if (!detected?.ok) {
      toast(detected?.error || 'bin\\larp.exe was not found there.', 'err', 'Launcher folder not found');
      return;
    }
    state.config.launcherRoot = detected.normalizedRoot;
    if (detected.normalizedGameRoot) state.config.gameRoot = detected.normalizedGameRoot;
    state.validation = detected.validation;
    scheduleSave();
    toast('Launcher folder set.', 'ok', 'Folder updated');
    render();
    loadCache();
    loadMods();
    return;
  }

  const { detectGameRoot } = { detectGameRoot: null };
  state.config.gameRoot = folder;
  scheduleSave();
  const result = await loadValidation();
  if (result?.game?.exe?.exists) toast('Game folder set.', 'ok', 'Folder updated');
  else toast('game_scarlett_master.exe was not found in that folder.', 'warn', 'Check the game folder');
  render();
}

async function autoDetect() {
  const folder = await api.dialog.pickFolder({
    title: 'Select any folder containing the Larp package',
    defaultPath: state.config.launcherRoot || state.config.gameRoot,
    buttonLabel: 'Scan this folder',
  });
  if (!folder) return;
  const detected = await api.install.autoDetect(folder);
  if (!detected?.ok) {
    toast(detected?.error || 'Could not find bin\\larp.exe.', 'err', 'Auto-detect failed');
    return;
  }
  state.config.launcherRoot = detected.normalizedRoot;
  if (detected.normalizedGameRoot) state.config.gameRoot = detected.normalizedGameRoot;
  state.validation = detected.validation;
  scheduleSave();
  toast(
    detected.normalizedGameRoot ? 'Launcher and game folders detected.' : 'Launcher detected. Set the game folder next.',
    'ok',
    'Auto-detect complete',
  );
  render();
  loadCache();
  loadMods();
}

async function runHeap(mb) {
  if (mb === 'custom') {
    openHeapModal();
    return;
  }
  state.busy.add('heap');
  state.heapResult = null;
  render();
  try {
    const result = await api.tools.nvProfile(Number(mb));
    state.heapResult = result;
    if (result.ok) toast(`Shader heap set to ${mb} MB.`, 'ok', 'NVIDIA profile updated');
    else toast(result.error || result.output || 'The command failed. Run as administrator.', 'err', 'Shader heap failed');
  } finally {
    state.busy.delete('heap');
    render();
  }
}

function openHeapModal() {
  const rec = state.hardware?.recommendation?.heapMb || 2048;
  openModal({
    title: 'Custom shader heap',
    sub: 'Writes the NVAPI shader heap value through larp.exe. Administrator rights are required.',
    icon: 'zap',
    body: `<div class="field" style="border-top:0;padding-top:0">
      <div class="field-info">
        <div class="field-label">Heap size</div>
        <div class="field-help">The documented values are 1024 MB for 8 GB cards and 2048 MB for 12 GB+. Values below 1024 are not recommended.</div>
      </div>
      <div class="field-control"><input class="input w-md" id="heapCustom" type="number" min="256" max="8192" step="256" value="${rec}" /><span class="input-suffix">MB</span></div>
    </div>
    <div class="note warn">${icon('shield')} <span>Close the game before changing the shader heap.</span></div>`,
    foot: `<button class="btn btn-secondary" data-action="modal:close">Cancel</button><div class="right"><button class="btn btn-primary" data-action="heap:customApply">${icon('zap', 'icon-sm')} Apply</button></div>`,
  });
}

async function runPackLogs() {
  if (state.busy.has('pack')) return;
  state.busy.add('pack');
  render();
  try {
    const result = await api.tools.zipLogs();
    state.packResult = result;
    if (result.ok) toast(result.archive ? `Created ${result.archive.name}` : 'Logs archived.', 'ok', 'Log package ready');
    else toast(result.error || result.output || 'Packaging failed.', 'err', 'Log packager');
    loadLogsData();
  } finally {
    state.busy.delete('pack');
    render();
  }
}

async function runBackup() {
  if (state.busy.has('backup')) return;
  state.busy.add('backup');
  render();
  try {
    const result = await api.tools.backupCreate();
    if (result.ok) {
      toast(`${result.name} · ${fmtBytes(result.bytes)}`, 'ok', 'Saves backed up');
      await loadBackups();
    } else {
      toast(result.error || 'Could not create the archive.', 'err', 'Backup failed');
    }
  } finally {
    state.busy.delete('backup');
    render();
  }
}

async function clearCacheFlow() {
  if (isRunning()) {
    toast('Stop the current session before clearing the shader cache.', 'warn');
    return;
  }
  if (!state.cache?.exists) {
    toast('The shader cache is already empty.', 'info');
    return;
  }
  if (state.config.prefs.confirmDangerous) {
    const yes = await askConfirm({
      title: 'Clear the shader cache?',
      message: `This deletes <code>${esc(state.cache.path)}</code> (${fmtBytes(state.cache.bytes)}, ${(state.cache.files || 0).toLocaleString()} files).<br /><br />The game rebuilds it on the next launch. This is the documented fix for AMD access-violation crashes and stale shaders after updating larp.exe.`,
      confirmLabel: 'Delete cache',
    });
    if (!yes) return;
  }
  const result = await api.tools.clearCache();
  if (result.ok) {
    toast(`Freed ${fmtBytes(result.bytes || 0)}.`, 'ok', 'Shader cache cleared');
    loadCache();
  } else {
    toast(result.error || 'Could not delete the cache.', 'err');
  }
}

async function openProfilePicker() {
  const rows = Object.entries(state.config.profiles)
    .map(
      ([id, value]) => `<button class="mod-row" style="text-align:left;cursor:pointer;border-color:${id === state.config.activeProfile ? 'var(--accent-line)' : 'var(--line)'};background:${id === state.config.activeProfile ? 'var(--accent-soft)' : 'rgba(255,255,255,.022)'}" data-action="setProfile" data-profile="${esc(id)}" data-close="1">
        <span class="profile-radio ${id === state.config.activeProfile ? 'active' : ''}" style="border-color:${id === state.config.activeProfile ? 'var(--accent)' : ''}"></span>
        <span class="mod-row-main"><strong>${esc(value.label)}</strong><span>${esc(value.blurb || '')}</span></span>
        <span class="badge ${id === state.config.activeProfile ? 'ok' : ''}">${id === state.config.activeProfile ? 'Active' : 'Use'}</span>
      </button>`,
    )
    .join('');
  openModal({
    title: 'Launch profile',
    sub: 'Profiles keep separate environment variables and INI values.',
    icon: 'sliders',
    body: `<div class="mod-list">${rows}</div>`,
    foot: `<span class="hint">The Series S profile is the safest starting point on 8–12 GB cards.</span><div class="right"><button class="btn btn-secondary" data-action="nav" data-page="performance" data-close="1">Tune profiles</button></div>`,
  });
}

function openAboutModal() {
  const info = state.appInfo;
  openModal({
    title: 'Titan Launcher',
    sub: 'A local front-end for the larp Xbox Series → Windows compatibility layer.',
    icon: 'shield',
    body: `<div class="about-hero">
        <div class="about-logo" style="width:76px;height:76px">${MARK}</div>
        <div><h3>Titan Launcher</h3><p>Version ${esc(info?.version || '1.0.0')} · Electron ${esc(info?.electron || '—')}</p></div>
      </div>
      <div class="about-meta">
        <div class="kv"><div class="kv-label">User data</div><div class="kv-value mono" style="font-size:10px">${esc(truncate(info?.userData || '', 42))}</div></div>
        <div class="kv"><div class="kv-label">Platform</div><div class="kv-value">${esc(info?.platform || 'win32')} ${esc(info?.arch || '')}</div></div>
      </div>
      <div class="note info">${icon('info')} <span>This launcher ships no game files and is not affiliated with the game’s publisher. You need your own copy of the title and the larp package.</span></div>
      <div class="about-links">
        <button class="btn btn-sm btn-secondary" data-action="open:external" data-url="https://github.com/gamingwithhomie/larp">larp project</button>
        <button class="btn btn-sm btn-secondary" data-action="open:external" data-url="https://github.com/gamingwithhomie/larp/tree/main/docs">Documentation</button>
        <button class="btn btn-sm btn-secondary" data-action="open:external" data-url="https://fluxer.gg/AIsq2bg7">Community</button>
      </div>`,
    foot: `<span class="hint">Titan Launcher 1.0.0</span><div class="right"><button class="btn btn-primary" data-action="modal:close">Close</button></div>`,
  });
}

/* ---------------------------------------------------------------
   modals
--------------------------------------------------------------- */

function openModal({ title, sub = '', icon: iconName = 'info', body, foot = '', size = '' }) {
  state.modal = {};
  modalRoot.innerHTML = `<div class="modal ${size}" role="dialog" aria-modal="true" aria-label="${esc(title)}">
    <div class="modal-head">
      <div class="card-icon">${icon(iconName)}</div>
      <div><h2 class="modal-title">${esc(title)}</h2>${sub ? `<p class="modal-sub">${sub}</p>` : ''}</div>
      <button class="modal-close" data-action="modal:close" aria-label="Close">${icon('x', 'icon-sm')}</button>
    </div>
    <div class="modal-body">${body}</div>
    <div class="modal-foot">${foot}</div>
  </div>`;
  modalRoot.classList.add('open');
}

function closeModal() {
  const modal = state.modal;
  state.modal = null;
  state.confirm = null;
  modalRoot.classList.remove('open');
  modalRoot.innerHTML = '';
  if (modal?.onClose) modal.onClose();
}

function askConfirm({ title, message, confirmLabel = 'Continue', danger = true }) {
  return new Promise((resolve) => {
    let settled = false;
    const settle = (value) => {
      if (settled) return;
      settled = true;
      resolve(value);
    };
    state.modal = { onClose: () => settle(false) };
    modalRoot.innerHTML = `<div class="modal narrow" role="dialog" aria-modal="true" aria-label="${esc(title)}">
      <div class="modal-head">
        <div class="card-icon" style="border-color:${danger ? 'rgba(255,107,122,.3)' : 'var(--accent-line)'};background:${danger ? 'rgba(255,107,122,.09)' : 'var(--accent-soft)'};color:${danger ? 'var(--red)' : 'var(--accent)'}">${icon(danger ? 'alert' : 'info')}</div>
        <div><h2 class="modal-title">${esc(title)}</h2></div>
        <button class="modal-close" data-action="modal:close" aria-label="Close">${icon('x', 'icon-sm')}</button>
      </div>
      <div class="modal-body"><div class="confirm-copy">${message}</div></div>
      <div class="modal-foot">
        <button class="btn btn-secondary" data-action="modal:close">Cancel</button>
        <div class="right"><button class="btn ${danger ? 'btn-danger' : 'btn-primary'}" data-action="confirm:yes">${esc(confirmLabel)}</button></div>
      </div>
    </div>`;
    modalRoot.classList.add('open');
    state.confirm = () => {
      settle(true);
      closeModal();
    };
  });
}

function openIniModal(preferred) {
  state.busy.add('ini');
  render();
  api.tools
    .iniList()
    .then(async (result) => {
      if (!result?.ok) {
        toast(result?.error || 'Could not list INI files.', 'err');
        throw new Error('ini-list');
      }
      state.ini.files = result.files;
      const files = result.files;
      if (!files.length) {
        openModal({
          title: 'No editable files found',
          sub: 'Options, settings and controls files live in the Larp folder.',
          icon: 'file',
          body: `<div class="empty"><span class="empty-ico">${icon('file')}</span><strong>Nothing to edit yet</strong><span>Set the launcher folder in Setup. The editor can open options.ini, settings.ini, controls.ini, cfg and txt files inside it.</span></div>`,
          foot: `<button class="btn btn-secondary" data-action="modal:close">Close</button><div class="right"><button class="btn btn-primary" data-action="nav" data-page="setup" data-close="1">Open Setup</button></div>`,
        });
        return;
      }
      const active =
        files.find((f) => f.path === preferred)?.path ||
        files.find((f) => f.path === state.ini.active)?.path ||
        files[0].path;
      const read = await api.tools.iniRead(active);
      if (!read?.ok) {
        toast(read?.error || 'Could not read the file.', 'err');
        return;
      }
      state.ini = { files, active, text: read.text || '', original: read.text || '', meta: files.find((f) => f.path === active) };
      state.ini.eol = (read.text || '').includes('\r\n') ? '\r\n' : '\n';
      renderIniModal();
    })
    .catch(() => {})
    .finally(() => {
      state.busy.delete('ini');
      refreshIf('input');
    });
}

function renderIniModal() {
  const files = state.ini.files
    .map(
      (file) => `<button class="ini-file ${file.path === state.ini.active ? 'active' : ''}" data-action="ini:select" data-path="${esc(file.path)}" title="${esc(file.path)}">${esc(file.name)}</button>`,
    )
    .join('');
  const active = state.ini.meta;
  const dirty = state.ini.text !== state.ini.original;
  openModal({
    title: 'INI editor',
    sub: 'Only files inside the Larp package can be opened. A timestamped backup is written before each save.',
    icon: 'edit',
    size: 'wide',
    body: `<div class="ini-layout">
      <div class="ini-files">${files}</div>
      <div class="ini-editor">
        <input class="input" readonly value="${esc(state.ini.active || '')}" aria-label="Selected file" />
        <textarea class="ini-textarea" id="iniText" spellcheck="false">${esc(state.ini.text)}</textarea>
        <div class="ini-meta">
          <span>${active ? `${fmtBytes(active.size)} · edited ${fmtRelative(active.modified)}` : ''}</span>
          <span style="margin-left:auto;color:${dirty ? 'var(--amber)' : 'var(--dim)'}">${dirty ? 'Unsaved changes' : 'Saved'}</span>
        </div>
      </div>
    </div>`,
    foot: `<span class="hint">Line endings are preserved as-is.</span><div class="right"><button class="btn btn-secondary" data-action="modal:close">Close</button><button class="btn btn-ghost" data-action="ini:reload">Reload</button><button class="btn btn-primary" data-action="ini:save">${icon('save', 'icon-sm')} Save file</button></div>`,
  });
}

async function selectIni(path) {
  const read = await api.tools.iniRead(path);
  if (!read?.ok) {
    toast(read?.error || 'Could not read the file.', 'err');
    return;
  }
  state.ini.active = path;
  state.ini.text = read.text || '';
  state.ini.original = read.text || '';
  state.ini.meta = state.ini.files.find((f) => f.path === path);
  renderIniModal();
}

async function saveIni() {
  const textarea = document.getElementById('iniText');
  if (!textarea || !state.ini.active) return;
  const eol = state.ini.eol === '\r\n' ? '\r\n' : '\n';
  const text = textarea.value.replace(/\r\n/g, '\n').replace(/\n/g, eol);
  const result = await api.tools.iniWrite(state.ini.active, text);
  if (!result?.ok) {
    toast(result?.error || 'Could not save the file.', 'err');
    return;
  }
  state.ini.text = text;
  state.ini.original = text;
  state.ini.meta = { ...(state.ini.meta || {}), size: new TextEncoder().encode(text).length, modified: new Date().toISOString() };
  toast(result.backup ? `Saved. Backup: ${truncate(result.backup.split(/[\\/]/).pop(), 34)}` : 'File saved.', 'ok', 'INI updated');
  renderIniModal();
  loadValidation();
}

function openModsModal() {
  api.tools.modsList().then((result) => {
    if (!result?.ok) {
      toast(result?.error || 'Could not read the mods folder.', 'err');
      return;
    }
    state.mods = result;
    const renderMods = () => {
      const column = (title, items, enabled) => `<div class="mod-col">
        <h4>${title} ${badge('', String(items.length))}</h4>
        <div class="mod-list">
          ${
            items.length
              ? items
                  .map(
                    (item) => `<div class="mod-row">
                      <span class="mod-row-main"><strong>${esc(item.name)}</strong><span>${fmtBytes(item.size)} · ${fmtRelative(item.modified)}</span></span>
                      <button class="btn btn-sm ${enabled ? 'btn-secondary' : 'btn-primary'}" data-action="mod:toggle" data-name="${esc(item.name)}" data-enabled="${enabled ? '0' : '1'}">${enabled ? 'Disable' : 'Enable'}</button>
                    </div>`,
                  )
                  .join('')
              : `<div class="empty" style="padding:16px"><span>${enabled ? 'No enabled mods.' : 'No disabled mods.'}</span></div>`
          }
        </div>
      </div>`;
      const body = `<div class="mods-grid">${column('Enabled', state.mods.enabled, true)}${column('Disabled', state.mods.disabled, false)}</div>
        <div class="note info">${icon('info')} <span>Only <code>.dll</code> and <code>.asi</code> files are listed. The loader scans <code>mods\\</code> at startup — restart the game after enabling or disabling a mod.</span></div>`;
      openModal({
        title: 'Mods manager',
        sub: 'Toggle DLL / ASI mods without deleting them.',
        icon: 'layers',
        body,
        foot: `<button class="btn btn-secondary" data-action="modal:close">Close</button><div class="right"><button class="btn btn-ghost" data-action="setup:open" data-kind="mods">Open mods folder</button></div>`,
      });
    };
    renderMods();
  });
}

function openBackupsModal() {
  api.tools.backupList().then((result) => {
    state.backups = result?.ok ? result.backups : [];
    const rows = state.backups.length
      ? state.backups
          .map(
            (item) => `<div class="backup-row">
              <span class="card-icon neutral" style="width:30px;height:30px;border-radius:9px">${icon('save', 'icon-sm')}</span>
              <span class="backup-main"><strong>${esc(item.name)}</strong><span>${fmtBytes(item.size)} · ${fmtDate(item.modified)}</span></span>
              <button class="btn btn-sm btn-secondary" data-action="backup:restore" data-path="${esc(item.path)}">Restore</button>
              <button class="btn btn-icon btn-sm btn-ghost" data-action="backup:delete" data-path="${esc(item.path)}" title="Delete">${icon('trash', 'icon-sm')}</button>
            </div>`,
          )
          .join('')
      : `<div class="empty"><span class="empty-ico">${icon('save')}</span><strong>No backups yet</strong><span>Create one before migrating saves or reinstalling the game.</span></div>`;
    openModal({
      title: 'Save backup manager',
      sub: 'Zips saves\\ and storage\\ into the launcher’s backup folder. Restoring makes a safety copy first.',
      icon: 'save',
      body: `<div class="backup-list">${rows}</div>`,
      foot: `<button class="btn btn-secondary" data-action="modal:close">Close</button><div class="right"><button class="btn btn-ghost" data-action="folder:open" data-kind="backups">Open folder</button><button class="btn btn-primary" data-action="backup:now">${icon('save', 'icon-sm')} Back up now</button></div>`,
    });
  });
}

function openHeapResultModal(result) {
  openModal({
    title: result.ok ? 'Shader heap updated' : 'Shader heap failed',
    sub: result.ok ? 'NVIDIA NVAPI profile written through larp.exe.' : 'This usually needs an elevated console.',
    icon: result.ok ? 'check' : 'alert',
    body: `<div class="tool-result ${result.ok ? 'ok' : 'err'}">${esc(result.output || result.error || 'No output.')}</div>
      ${result.needsAdmin || !result.ok ? `<div class="note warn">${icon('shield')} <span>Close the launcher, right-click it → <strong>Run as administrator</strong>, then try again.</span></div>` : ''}`,
    foot: `<button class="btn btn-secondary" data-action="modal:close">Close</button><div class="right"><button class="btn btn-primary" data-action="modal:close">Done</button></div>`,
  });
}

/* ---------------------------------------------------------------
   actions dispatcher
--------------------------------------------------------------- */

async function handleAction(action, el) {
  const data = el.dataset;
  switch (action) {
    case 'win:minimize':
      api.window.minimize();
      return;
    case 'win:maximize':
      await api.window.toggleMaximize();
      return;
    case 'win:close':
      api.window.close();
      return;
    case 'modal:close':
      closeModal();
      return;
    case 'confirm:yes':
      if (state.confirm) state.confirm();
      return;
    case 'nav': {
      const page = data.page;
      if (data.close) closeModal();
      navigate(page);
      return;
    }
    case 'launch':
      await launchGame();
      return;
    case 'preload':
      await startPreload(false);
      return;
    case 'stop':
      await stopGame();
      return;
    case 'about':
      openAboutModal();
      return;
    case 'openProfiles':
      openProfilePicker();
      return;
    case 'setProfile':
      state.config.activeProfile = data.profile;
      state.config.prefs.defaultProfile = data.profile;
      scheduleSave(true);
      if (data.close) closeModal();
      toast(`${state.config.profiles[data.profile]?.label || data.profile} profile selected.`, 'info');
      render();
      return;
    case 'validate':
      await validateNow(true);
      return;
    case 'setup:copyReport': {
      const report = buildDiagnosticReport();
      try {
        await navigator.clipboard.writeText(report);
        toast('Diagnostic report copied to clipboard.', 'ok');
      } catch {
        toast('Could not copy the report automatically.', 'err');
      }
      return;
    }
    case 'setup:pick':
      await pickFolderFor(data.kind || 'launcher');
      return;
    case 'setup:autoDetect':
      await autoDetect();
      return;
    case 'setup:clear':
      if (data.kind === 'game') state.config.gameRoot = null;
      else state.config.launcherRoot = null;
      scheduleSave(true);
      state.validation = null;
      render();
      await loadValidation();
      render();
      toast('Path cleared.', 'info');
      return;
    case 'setup:open':
      await openFolder(data.kind);
      return;
    case 'setup:configure': {
      const result = await api.install.runConfigure();
      if (result.ok) toast('configure.cmd opened in a console window.', 'ok');
      else toast(result.error || 'configure.cmd was not found.', 'err');
      return;
    }
    case 'setup:writeGameDir': {
      const result = await api.install.writeGameDir();
      if (result.ok) {
        toast(`game-dir.txt → ${result.gameRoot}`, 'ok', 'Written');
        loadValidation();
      } else {
        toast(result.error || 'Could not write game-dir.txt.', 'err');
      }
      return;
    }
    case 'perf:reset': {
      if (state.config.prefs.confirmDangerous) {
        const yes = await askConfirm({
          title: 'Reset this profile?',
          message: `Clears every <code>LARP_*</code> variable and INI value for <strong>${esc(profile().label)}</strong>. Launch mode and script stay as they are.`,
          confirmLabel: 'Reset profile',
        });
        if (!yes) return;
      }
      const target = profile();
      target.env = {};
      target.ini = { resolution: '', stream_budget: '' };
      scheduleSave(true);
      state.heapResult = null;
      render();
      toast('Profile reset to defaults.', 'ok');
      return;
    }
    case 'heap:run':
      await runHeap(data.mb);
      return;
    case 'heap:customApply': {
      const input = document.getElementById('heapCustom');
      const value = Math.max(256, Math.min(8192, Number(input?.value) || 2048));
      closeModal();
      await runHeap(String(value));
      return;
    }
    case 'cache:clear':
      await clearCacheFlow();
      return;
    case 'cache:refresh':
      await loadCache();
      render();
      return;
    case 'quick:cache':
      if (!state.cache) await loadCache();
      await clearCacheFlow();
      return;
    case 'quick:pack':
      await runPackLogs();
      return;
    case 'quick:backup':
      await runBackup();
      return;
    case 'quick:update':
      await loadUpdate(true);
      navigate('tools');
      return;
    case 'logs:pack':
      await runPackLogs();
      return;
    case 'logs:refresh':
      await loadLogsData();
      return;
    case 'log:select':
      state.logs.active = data.path;
      if (data.path !== 'session') {
        await refreshLogData();
      }
      render();
      ensureLogTimer();
      return;
    case 'log:copy': {
      const text = logViewerText();
      try {
        await navigator.clipboard.writeText(text);
        toast('Log copied to clipboard.', 'ok');
      } catch {
        const area = document.createElement('textarea');
        area.value = text;
        document.body.appendChild(area);
        area.select();
        document.execCommand('copy');
        area.remove();
        toast('Log copied to clipboard.', 'ok');
      }
      return;
    }
    case 'show:file':
      if (data.path) await api.app.showItem(data.path);
      return;
    case 'folder:open':
      await openFolder(data.kind);
      return;
    case 'open:external':
      if (data.url) {
        const result = await api.app.openExternal(data.url);
        if (!result.ok) toast(result.error || 'Could not open the link.', 'err');
      }
      return;
    case 'copy':
      if (data.copy) {
        try {
          await navigator.clipboard.writeText(data.copy);
          toast('Copied to clipboard.', 'ok');
        } catch {
          toast('Could not copy automatically.', 'err');
        }
      }
      return;
    case 'tools:refresh':
      state.cache = null;
      state.mods = null;
      state.backups = null;
      state.updateChecked = false;
      await loadToolsData();
      await loadHardware();
      render();
      toast('Tools refreshed.', 'info');
      return;
    case 'hardware:refresh':
      await loadHardware(true);
      render();
      toast('Hardware scan complete.', 'ok');
      return;
    case 'windows:graphics': {
      const result = await api.app.openWindowsGraphics();
      if (!result.ok) toast(result.error || 'Could not open Windows Graphics settings.', 'err');
      return;
    }
    case 'update:check':
      await loadUpdate(true);
      return;
    case 'backup:now':
      await runBackup();
      if (state.modal) openBackupsModal();
      return;
    case 'backup:manage':
      openBackupsModal();
      return;
    case 'backup:restore': {
      const path = data.path;
      const yes = await askConfirm({
        title: 'Restore this backup?',
        message: `This overwrites <code>saves\\</code> and <code>storage\\</code> in the game data folder with the contents of <code>${esc(path?.split(/[\\/]/).pop() || '')}</code>.<br /><br />A safety backup of the current state is created first.`,
        confirmLabel: 'Restore saves',
      });
      if (!yes) return;
      const result = await api.tools.backupRestore(path);
      if (result.ok) {
        toast('Save files restored.', 'ok', 'Restore complete');
        loadBackups();
      } else {
        toast(result.error || 'Restore failed.', 'err');
      }
      return;
    }
    case 'backup:delete': {
      const yes = await askConfirm({
        title: 'Delete this archive?',
        message: 'The backup zip is removed permanently. This cannot be undone.',
        confirmLabel: 'Delete archive',
      });
      if (!yes) return;
      const result = await api.tools.backupDelete(data.path);
      if (result.ok) {
        toast('Archive deleted.', 'ok');
        await loadBackups();
        if (state.modal) openBackupsModal();
      } else toast(result.error || 'Could not delete the archive.', 'err');
      return;
    }
    case 'mods:manage':
      openModsModal();
      return;
    case 'mod:toggle': {
      const result = await api.tools.modToggle(data.name, data.enabled === '1');
      if (result.ok) {
        state.mods = result;
        toast(`${data.name} ${data.enabled === '1' ? 'enabled' : 'disabled'}.`, 'ok');
        openModsModal();
      } else toast(result.error || 'Could not move the mod file.', 'err');
      return;
    }
    case 'ini:open':
      openIniModal();
      return;
    case 'ini:select':
      await selectIni(data.path);
      return;
    case 'ini:reload':
      if (state.ini.active) await selectIni(state.ini.active);
      return;
    case 'ini:save':
      await saveIni();
      return;
    case 'ds:off': {
      state.config.profiles[state.config.activeProfile].env.LARP_DS_LIGHTBAR = 'off';
      scheduleSave(true);
      render();
      toast('DualSense lightbar will be turned off.', 'ok');
      return;
    }
    case 'env:clear':
      if (data.key) {
        deleteEnvKey(data.key);
        scheduleSave(true);
        render();
        toast(`${data.key} reset to auto.`, 'info');
      }
      return;
    case 'env:remove':
      if (data.key) {
        deleteEnvKey(data.key);
        scheduleSave(true);
        render();
        toast(`${data.key} removed.`, 'info');
      }
      return;
    case 'env:add': {
      const keyInput = document.getElementById('envKey');
      const valueInput = document.getElementById('envValue');
      const key = (keyInput?.value || '').trim();
      const value = (valueInput?.value || '').trim();
      if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(key)) {
        toast('Variable names may only contain letters, numbers and underscores.', 'err');
        return;
      }
      state.config.profiles[state.config.activeProfile].env[key] = value;
      scheduleSave(true);
      render();
      toast(`${key} added.`, 'ok');
      return;
    }
    case 'accent':
      if (ACCENTS.includes(data.value)) {
        state.config.prefs.accent = data.value;
        scheduleSave(true);
        render();
      }
      return;
    case 'settings:reset': {
      const yes = await askConfirm({
        title: 'Reset all launcher settings?',
        message: 'Restores every preference and profile default. Your launcher and game folder paths are kept, and no Larp files are touched.',
        confirmLabel: 'Reset settings',
      });
      if (!yes) return;
      const result = await api.config.reset();
      if (result?.ok) {
        state.config = result.config;
        render();
        toast('Launcher settings reset.', 'ok');
      } else toast(result?.error || 'Could not reset settings.', 'err');
      return;
    }
    case 'exit:diagnose': {
      const input = document.getElementById('exitCodeInput');
      state.exitInput = input?.value || '';
      const result = diagnoseExit(state.exitInput);
      state.exitResult = result;
      render();
      return;
    }
    default:
      break;
  }
}

function buildDiagnosticReport() {
  const v = state.validation;
  const hw = state.hardware;
  const lines = [
    `Titan Launcher ${state.appInfo?.version || '1.0.0'} diagnostic report`,
    `Generated: ${new Date().toISOString()}`,
    `Launcher folder: ${v?.paths?.root || state.config.launcherRoot || '(not set)'}`,
    `Game folder: ${v?.paths?.gameRoot || state.config.gameRoot || '(not set)'}`,
    `Profile: ${profile().label} (${state.config.activeProfile})`,
    `Ready: ${v?.ready ? 'yes' : 'no'} · score ${v?.score ?? 0}% · warnings ${v?.warnings ?? 0}`,
    '',
    'Hardware:',
    hw?.ok
      ? `  CPU: ${hw.cpu.name} (${hw.cpu.cores}C/${hw.cpu.threads}T)`
      : `  CPU: ${hw?.error || 'scan failed'}`,
    hw?.ok ? `  RAM: ${hw.ram.totalGB} GB · ${hw.ram.freeGB} GB free` : '',
    hw?.ok && hw.gpus.length
      ? hw.gpus.map((gpu) => `  GPU: ${gpu.name} · ${gpu.vramGB || '?'} GB · driver ${gpu.driver || '?'}`).join('\n')
      : '',
    hw?.ok ? `  OS: ${hw.os.caption} ${hw.os.version} (${hw.os.build})` : '',
    hw?.recommendation ? `  Suggested profile: ${hw.recommendation.profile}` : '',
    '',
    'Checks:',
    ...(v?.checks || []).map((check) => `  [${check.status.toUpperCase()}] ${check.label}: ${check.detail}`),
    '',
    'Titan Launcher is a front-end only. Attach the sanitised larp zip-logs archive when reporting engine issues.',
  ].filter(Boolean);
  return lines.join('\n');
}

function diagnoseExit(raw) {
  const text = String(raw || '').trim();
  if (!text) return null;
  let code;
  if (/^0x[0-9a-f]+$/i.test(text)) code = parseInt(text.slice(2), 16);
  else code = Number(text);
  if (!Number.isFinite(code)) return { title: 'Not a number', hex: '—', code: text, fixes: ['Enter a decimal code (e.g. -1073741819) or a hex value (e.g. 0xC0000005).'] };
  if (code > 0x7fffffff) code -= 0x100000000;
  const known = state.exitCodes.find((item) => Number(item.code) === code);
  if (known) return known;
  return {
    code,
    hex: `0x${(code >>> 0).toString(16).toUpperCase()}`,
    title: 'Unknown exit code',
    fixes: ['Run the log packager and attach the archive to a GitHub issue, along with your GPU and driver version.'],
  };
}

async function openFolder(kind) {
  const paths = state.validation?.paths || {};
  let target = null;
  if (kind === 'launcher') target = paths.root || state.config.launcherRoot;
  else if (kind === 'game') target = paths.gameRoot || state.config.gameRoot;
  else if (kind === 'logs') target = paths.logs || (paths.root ? `${paths.root}\\logs` : null);
  else if (kind === 'cache') target = paths.cache || (paths.root ? `${paths.root}\\cache` : null);
  else if (kind === 'mods') target = paths.root ? `${paths.root}\\mods` : null;
  else if (kind === 'backups') {
    const result = await api.app.openUserDir('backups');
    if (!result.ok) toast(result.error || 'Could not open the backup folder.', 'err');
    return;
  } else if (kind === 'config') {
    await api.app.revealConfig();
    return;
  }
  if (!target) {
    toast('Set the launcher folder first.', 'warn');
    return;
  }
  const result = await api.app.openPath(target);
  if (!result.ok) toast(result.error || 'Could not open that folder.', 'err');
}

/* ---------------------------------------------------------------
   toasts
--------------------------------------------------------------- */

function toast(message, type = 'info', title = '') {
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  const iconName = type === 'ok' ? 'check' : type === 'err' ? 'alert' : 'info';
  const heading = title || (type === 'ok' ? 'Done' : type === 'err' ? 'Error' : 'Note');
  el.innerHTML = `<span class="toast-ico">${icon(iconName)}</span>
    <span class="toast-copy"><strong>${esc(heading)}</strong><span>${esc(message)}</span></span>
    <button class="toast-close" data-toast-close aria-label="Dismiss">${icon('x', 'icon-sm')}</button>`;
  toastsEl.appendChild(el);
  el.querySelector('[data-toast-close]').addEventListener('click', () => el.remove());
  setTimeout(() => {
    el.style.transition = 'opacity .25s, transform .25s';
    el.style.opacity = '0';
    el.style.transform = 'translateY(6px)';
    setTimeout(() => el.remove(), 260);
  }, type === 'err' ? 8000 : 4800);
}

/* ---------------------------------------------------------------
   global bindings
--------------------------------------------------------------- */

function bindGlobal() {
  document.addEventListener('click', (event) => {
    const navOnly = event.target.closest('[data-nav]:not([data-action])');
    if (navOnly) {
      event.preventDefault();
      navigate(navOnly.dataset.nav);
      return;
    }
    const control = event.target.closest('[data-action]');
    if (!control) return;
    if (control.disabled) return;
    event.preventDefault();
    handleAction(control.dataset.action, control).catch((error) => {
      console.error(error);
      toast(String(error?.message || error), 'err');
    });
  });

  document.addEventListener('change', (event) => {
    const el = event.target.closest('[data-bind]');
    if (el) {
      bindValue(el);
      return;
    }
    if (event.target.matches('[data-kind="ds-lightbar"]')) {
      const field = event.target.closest('.field-control');
      const color = field?.querySelector('input[type="color"]');
      const env = state.config.profiles[state.config.activeProfile].env;
      if (event.target.checked) env.LARP_DS_LIGHTBAR = (color?.value || '#5fe3cf').replace('#', '').toUpperCase();
      else delete env.LARP_DS_LIGHTBAR;
      scheduleSave(true);
      render();
      return;
    }
    if (event.target.matches('[data-kind="log-tail"]')) {
      state.logs.tail = event.target.checked;
      ensureLogTimer();
      return;
    }
    if (event.target.matches('[data-kind="ds-color"]')) {
      const field = event.target.closest('.field-control');
      const toggle = field?.querySelector('.switch input');
      if (toggle) toggle.checked = true;
      state.config.profiles[state.config.activeProfile].env.LARP_DS_LIGHTBAR = event.target.value.replace('#', '').toUpperCase();
      scheduleSave(true);
      return;
    }  });

  document.addEventListener('input', (event) => {
    const el = event.target.closest('[data-bind]');
    if (!el) return;
    if (el.type === 'range') bindValue(el);
    if (el.id === 'exitCodeInput') state.exitInput = el.value;
    if (el.id === 'iniText' && state.ini) {
      state.ini.text = el.value;
      const meta = document.querySelector('.ini-meta span:last-child');
      if (meta) {
        const dirty = state.ini.text !== state.ini.original;
        meta.textContent = dirty ? 'Unsaved changes' : 'Saved';
        meta.style.color = dirty ? 'var(--amber)' : 'var(--dim)';
      }
    }
  });

  modalRoot.addEventListener('click', (event) => {
    if (event.target === modalRoot) closeModal();
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      if (modalRoot.classList.contains('open')) {
        closeModal();
        return;
      }
      return;
    }
    const mod = event.ctrlKey || event.metaKey;
    if (mod && event.key === 'Enter') {
      event.preventDefault();
      launchGame();
      return;
    }
    if (mod && event.shiftKey && event.key.toLowerCase() === 'p') {
      event.preventDefault();
      startPreload(false);
      return;
    }
    if (mod && /^[1-7]$/.test(event.key)) {
      event.preventDefault();
      navigate(PAGE_IDS[Number(event.key) - 1]);
      return;
    }
    if (event.key === 'F5') {
      event.preventDefault();
      validateNow(true);
      loadHardware(true);
      loadCache();
      loadMods();
    }
  });

  api.window.onMaximized((value) => document.body.classList.toggle('maximized', !!value));
  api.launch.onEvent(handleLaunchEvent);
  const titlebar = document.querySelector('.titlebar');
  titlebar?.addEventListener('dblclick', (event) => {
    if (event.target.closest('.window-controls')) return;
    api.window.toggleMaximize();
  });
  api.onTrayLaunch((result) => {
    if (result?.ok) {
      state.status = result.status;
      toast('Launched from the tray.', 'ok');
    } else if (result?.error) toast(result.error, 'err');
    render();
  });

  window.addEventListener('error', (event) => {
    state.errors.push(String(event.message));
  });
  window.addEventListener('unhandledrejection', (event) => {
    state.errors.push(String(event.reason));
  });
}

/* ---------------------------------------------------------------
   boot
--------------------------------------------------------------- */

async function boot() {
  const params = new URLSearchParams(location.search);
  state.shot = params.get('shot') === '1';

  setMarks();
  injectNavIcons();
  bindGlobal();

  try {
    const [config, status, info] = await Promise.all([api.config.get(), api.launch.status(), api.app.info()]);
    state.config = config;
    state.status = status;
    state.appInfo = info;
  } catch (error) {
    console.error(error);
    document.body.innerHTML = `<div style="padding:40px;color:#fff;font-family:sans-serif">Titan Launcher failed to start: ${esc(error)}</div>`;
    return;
  }

  document.body.classList.toggle('maximized', await api.window.isMaximized());
  updateChrome();

  const requested = params.get('page');
  navigate(requested || state.config.prefs.startPage || 'overview', { initial: true });

  state.runtimeTimer = setInterval(() => {
    updateRuntime();
    if (isRunning()) updateChrome();
  }, 1000);

  window.__titanGo = (page) => navigate(page);
  window.__titanReady = true;
  window.__titanReport = () => ({
    page: state.page,
    ready: state.ready,
    paths: {
      launcherRoot: state.config.launcherRoot,
      gameRoot: state.config.gameRoot,
    },
    validation: state.validation
      ? {
          ready: state.validation.ready,
          score: state.validation.score,
          checks: state.validation.checks.length,
          failures: state.validation.failures,
          warnings: state.validation.warnings,
        }
      : null,
    hardware: state.hardware?.ok ? { gpu: state.hardware.primaryGpu?.name, ram: state.hardware.ram?.totalGB } : null,
    navItems: document.querySelectorAll('.nav-item').length,
    errors: state.errors.slice(),
  });

  state.ready = true;
  loadHardware();
  loadValidation();
  loadCache();
  loadMods();
  loadBackups();
}

boot();
