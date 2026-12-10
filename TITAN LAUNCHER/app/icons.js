const PATHS = {
  play: '<path d="M8 5.2v13.6a.6.6 0 0 0 .92.5l10.4-6.8a.6.6 0 0 0 0-1l-10.4-6.8a.6.6 0 0 0-.92.5Z" fill="currentColor" stroke="none"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2.2" fill="currentColor" stroke="none"/>',
  home: '<path d="M3.5 10.6 12 3.4l8.5 7.2V20a1 1 0 0 1-1 1h-5.3v-6.2H9.8V21H4.5a1 1 0 0 1-1-1Z"/>',
  sliders: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9M4 12h5M13 12h7"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/><circle cx="11" cy="12" r="2"/>',
  gamepad: '<path d="M7.2 8h9.6a4 4 0 0 1 3.9 4.9l-1 3.9A3 3 0 0 1 17 19l-2-2H9l-2 2a3 3 0 0 1-2.8-2.2l-1-3.9A4 4 0 0 1 7.2 8Z"/><path d="M8 11v4M6 13h4"/><path d="M15.4 12h.01M17.4 14h.01"/>',
  wrench: '<path d="M14.8 6.1a4.2 4.2 0 0 0-5.2 5.2L4 16.9 7.1 20l5.6-5.6a4.2 4.2 0 0 0 5.2-5.2l-2.5 2.5-2.4-2.4Z"/>',
  terminal: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m7 9.5 3 2.5-3 2.5M13 15h4"/>',
  settings: '<circle cx="12" cy="12" r="3.2"/><path d="M19.4 14.6a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5v.2a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1A1.7 1.7 0 0 0 4.6 9a1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.9.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.9V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z"/>',
  folder: '<path d="M3.2 7.2A2.2 2.2 0 0 1 5.4 5h3.8l2 2h7.4a2.2 2.2 0 0 1 2.2 2.2v8.6A2.2 2.2 0 0 1 18.6 20H5.4a2.2 2.2 0 0 1-2.2-2.2Z"/>',
  folderOpen: '<path d="M3.2 8.2A2.2 2.2 0 0 1 5.4 6h3.8l2 2h7.4a2 2 0 0 1 2 2v1.4H6.1a2.5 2.5 0 0 0-2.4 1.9L3 19.2Z"/><path d="m3.4 19.2 1.5-5a1.5 1.5 0 0 1 1.4-1.1h14.2a1.2 1.2 0 0 1 1.2 1.5l-1 4.2a2 2 0 0 1-2 1.5H5.2a2 2 0 0 1-1.8-1.1Z"/>',
  refresh: '<path d="M20.4 12a8.4 8.4 0 1 1-2.5-6M20.4 4.2v4.3h-4.3"/>',
  shield: '<path d="M12 3.2 4.6 6v6.1c0 4.4 3.1 7.4 7.4 8.7 4.3-1.3 7.4-4.3 7.4-8.7V6Z"/><path d="m8.6 12 2.4 2.4 4.5-4.6"/>',
  chip: '<rect x="7" y="7" width="10" height="10" rx="2"/><rect x="10" y="10" width="4" height="4" rx="1"/><path d="M10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4"/>',
  chart: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  download: '<path d="M12 3.5v11m0 0 4.2-4.2M12 14.5 7.8 10.3M4.5 19.5h15"/>',
  save: '<path d="M5 4h11.2L20 7.8V20H5Z"/><path d="M8.5 4v5.2h7V4M8.5 20v-6h8v6"/>',
  trash: '<path d="M4 7h16M9.5 7V4.5h5V7M6.3 7l1 13h9.4l1-13M10.2 11v5.5M13.8 11v5.5"/>',
  check: '<path d="m4.8 12.2 4.6 4.6L19.2 7"/>',
  alert: '<path d="M12 3.6 2.9 20h18.2Z"/><path d="M12 9.6v4.6M12 17.4h.01"/>',
  info: '<circle cx="12" cy="12" r="8.6"/><path d="M12 11v5.4M12 7.8h.01"/>',
  external: '<path d="M14.6 4H20v5.4M20 4l-8.7 8.7"/><path d="M19 14.5v4.3a1.2 1.2 0 0 1-1.2 1.2H5.2A1.2 1.2 0 0 1 4 18.8V6.2A1.2 1.2 0 0 1 5.2 5h4.3"/>',
  copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M15 5H6a1 1 0 0 0-1 1v9"/>',
  search: '<circle cx="11" cy="11" r="6.4"/><path d="m16 16 4.2 4.2"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  x: '<path d="m6 6 12 12M18 6 6 18"/>',
  minus: '<path d="M5 12h14"/>',
  maximize: '<rect x="4.5" y="4.5" width="15" height="15" rx="1.6"/>',
  restore: '<rect x="8" y="8" width="11.5" height="11.5" rx="1.4"/><path d="M5.5 15.5H4.5V5.5a1 1 0 0 1 1-1h10v1"/>',
  zap: '<path d="M13.4 2.8 5.2 13.6h5.6L10 21.2l8.8-11.4h-5.6Z"/>',
  layers: '<path d="m12 3.5 8.5 4.4-8.5 4.4-8.5-4.4Z"/><path d="m4 12.4 8 4.1 8-4.1M4 16.6l8 4.1 8-4.1"/>',
  cpu: '<rect x="6" y="6" width="12" height="12" rx="2.2"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/><path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3"/>',
  monitor: '<rect x="3" y="4.5" width="18" height="12" rx="2"/><path d="M8.5 20.5h7M12 16.5v4"/>',
  sparkles: '<path d="M12 3.5 13.6 9l5.5 1.6-5.5 1.6L12 17.7l-1.6-5.5L4.9 10.6 10.4 9Z"/><path d="M19 16.5v3M17.5 18h3"/>',
  package: '<path d="M12 3.4 20 7.7v8.6L12 20.6l-8-4.3V7.7Z"/><path d="M4.3 7.9 12 12l7.7-4.1M12 12v8.6"/>',
  disk: '<ellipse cx="12" cy="6" rx="7.5" ry="3"/><path d="M4.5 6v12c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3V6"/><path d="M4.5 12c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3"/>',
  harddrive: '<rect x="3" y="6" width="18" height="12" rx="2.4"/><path d="M3 13h18"/><path d="M7 16.5h.01M10 16.5h.01"/>',
  clock: '<circle cx="12" cy="12" r="8.6"/><path d="M12 7.5V12l3 1.8"/>',
  chevronDown: '<path d="m6 9 6 6 6-6"/>',
  chevronRight: '<path d="m9 6 6 6-6 6"/>',
  power: '<path d="M12 3v8"/><path d="M6.2 6.6a8 8 0 1 0 11.6 0"/>',
  link: '<path d="M10 14a4.2 4.2 0 0 0 6 0l2.3-2.3a4.2 4.2 0 0 0-6-6L11 7"/><path d="M14 10a4.2 4.2 0 0 0-6 0l-2.3 2.3a4.2 4.2 0 0 0 6 6L13 17"/>',
  file: '<path d="M6 3.5h7.5L19 9v11.5H6Z"/><path d="M13 3.5V9h6"/>',
  edit: '<path d="M4.5 19.5 5.4 15 16.2 4.2a2 2 0 0 1 2.8 0l.8.8a2 2 0 0 1 0 2.8L9 18.6Z"/><path d="m14.6 5.8 3.6 3.6"/>',
  arrowUpRight: '<path d="M7 17 17 7M8 7h9v9"/>',
  palette: '<path d="M12 3.5a8.5 8.5 0 0 0 0 17c1.4 0 2-.9 2-1.9 0-1.5-1.4-1.6-1.4-2.8 0-.9.8-1.6 1.8-1.6h1.8a4.3 4.3 0 0 0 4.3-4.3c0-3.6-3.8-6.4-8.5-6.4Z"/><path d="M7.5 9h.01M11 6.8h.01M15 7.6h.01M17.2 11h.01"/>',
  gauge: '<path d="M4.2 18a9 9 0 1 1 15.6 0"/><path d="m12 13.5 3.8-4.2"/><circle cx="12" cy="14.5" r="1.4" fill="currentColor" stroke="none"/>',
  keyboard: '<rect x="2.8" y="6" width="18.4" height="12" rx="2"/><path d="M6 9.5h.01M9 9.5h.01M12 9.5h.01M15 9.5h.01M18 9.5h.01M7.5 14h9"/>',
  headphones: '<path d="M4 14v-2a8 8 0 0 1 16 0v2"/><rect x="3" y="13.5" width="4" height="6.5" rx="1.6"/><rect x="17" y="13.5" width="4" height="6.5" rx="1.6"/>',
  database: '<ellipse cx="12" cy="5.5" rx="7.5" ry="2.8"/><path d="M4.5 5.5v6c0 1.6 3.4 2.9 7.5 2.9s7.5-1.3 7.5-2.9v-6"/><path d="M4.5 11.5v6c0 1.6 3.4 2.9 7.5 2.9s7.5-1.3 7.5-2.9v-6"/>',
  globe: '<circle cx="12" cy="12" r="8.6"/><path d="M3.6 12h16.8M12 3.4c2.4 2.3 3.6 5.2 3.6 8.6s-1.2 6.3-3.6 8.6c-2.4-2.3-3.6-5.2-3.6-8.6S9.6 5.7 12 3.4Z"/>',
  book: '<path d="M4 5.2A1.7 1.7 0 0 1 5.7 3.5H11v17H5.2a1.2 1.2 0 0 1-1.2-1.2Z"/><path d="M20 5.2a1.7 1.7 0 0 0-1.7-1.7H13v17h5.8a1.2 1.2 0 0 0 1.2-1.2Z"/>',
  bug: '<path d="M8 9a4 4 0 0 1 8 0v5a4 4 0 0 1-8 0Z"/><path d="M9 6.5 7.5 4.5M15 6.5l1.5-2M4 10h4M16 10h4M4 15h4M16 15h4M8.5 18 6 20.5M15.5 18l2.5 2.5M12 9v8"/>',
  power2: '<path d="M12 3.5V12"/><path d="M7.2 6.2a7 7 0 1 0 9.6 0"/>',
  dot: '<circle cx="12" cy="12" r="3" fill="currentColor" stroke="none"/>',
  arrowRight: '<path d="M4 12h15M13 6l6 6-6 6"/>',
  lock: '<rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/>',
  eye: '<path d="M2.6 12S6 5.8 12 5.8 21.4 12 21.4 12 18 18.2 12 18.2 2.6 12 2.6 12Z"/><circle cx="12" cy="12" r="2.7"/>',
  grid: '<rect x="4" y="4" width="6.5" height="6.5" rx="1.4"/><rect x="13.5" y="4" width="6.5" height="6.5" rx="1.4"/><rect x="4" y="13.5" width="6.5" height="6.5" rx="1.4"/><rect x="13.5" y="13.5" width="6.5" height="6.5" rx="1.4"/>',
  flask: '<path d="M9 3.5h6M10 3.5v6.2L4.8 18a2 2 0 0 0 1.7 3h11a2 2 0 0 0 1.7-3L14 9.7V3.5"/><path d="M7.5 15h9"/>',
  server: '<rect x="3.5" y="4" width="17" height="6.5" rx="1.8"/><rect x="3.5" y="13.5" width="17" height="6.5" rx="1.8"/><path d="M7 7.2h.01M7 16.8h.01"/>',
  github: '<path d="M9 19c-5 1.5-5-2.5-7-3m14 6v-3.87a3.37 3.37 0 0 0-.94-2.61c3.14-.35 6.44-1.54 6.44-7A5.44 5.44 0 0 0 20 4.77 5.07 5.07 0 0 0 19.91 1S18.73.65 16 2.48a13.38 13.38 0 0 0-7 0C6.27.65 5.09 1 5.09 1A5.07 5.07 0 0 0 5 4.77a5.44 5.44 0 0 0-1.5 3.78c0 5.42 3.3 6.61 6.44 7A3.37 3.37 0 0 0 9 18.13V22"/>',
};

export function icon(name, cls = '') {
  const body = PATHS[name] || PATHS.dot;
  return `<svg class="icon ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
}

export const MARK = `
<svg class="mark-svg" viewBox="0 0 64 64" fill="none" aria-hidden="true">
  <defs>
    <linearGradient id="tg" x1="32" y1="8" x2="32" y2="58" gradientUnits="userSpaceOnUse">
      <stop stop-color="#FFE29A"/><stop offset="0.55" stop-color="#FFC35C"/><stop offset="1" stop-color="#E89234"/>
    </linearGradient>
    <linearGradient id="tb" x1="8" y1="8" x2="56" y2="56" gradientUnits="userSpaceOnUse">
      <stop stop-color="#1C2030"/><stop offset="1" stop-color="#080A10"/>
    </linearGradient>
  </defs>
  <rect x="2" y="2" width="60" height="60" rx="15" fill="url(#tb)" stroke="#FFC35C" stroke-opacity=".16"/>
  <path d="M32 10.5 51 21.5v21L32 53.5 13 42.5v-21Z" stroke="url(#tg)" stroke-width="2.2" stroke-linejoin="round"/>
  <rect x="21.5" y="23.5" width="21" height="4.8" rx="2.1" fill="url(#tg)"/>
  <rect x="29.3" y="27.5" width="5.4" height="14.4" rx="1.6" fill="url(#tg)"/>
  <rect x="25.3" y="41.3" width="13.4" height="4.1" rx="1.5" fill="url(#tg)"/>
  <path d="M32 15.4l1.7 1.7-1.7 1.7-1.7-1.7Z" fill="#5FE3CF"/>
</svg>`;
