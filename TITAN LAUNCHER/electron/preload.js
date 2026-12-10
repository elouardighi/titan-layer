'use strict';

const { contextBridge, ipcRenderer } = require('electron');

function invoke(channel, ...args) {
  return ipcRenderer.invoke(channel, ...args);
}

function subscribe(channel, callback) {
  const listener = (_event, payload) => {
    try {
      callback(payload);
    } catch (error) {
      console.error(`[titan] listener failed for ${channel}`, error);
    }
  };
  ipcRenderer.on(channel, listener);
  return () => ipcRenderer.removeListener(channel, listener);
}

contextBridge.exposeInMainWorld('titan', {
  app: {
    info: () => invoke('app:info'),
    openExternal: (url) => invoke('app:openExternal', url),
    openPath: (target) => invoke('app:openPath', target),
    openWindowsGraphics: () => invoke('app:openWindowsGraphics'),
    showItem: (target) => invoke('app:showItem', target),
    revealConfig: () => invoke('config:reveal'),
    openUserDir: (kind) => invoke('tools:openUserDir', kind),
  },
  window: {
    minimize: () => invoke('win:minimize'),
    toggleMaximize: () => invoke('win:toggleMaximize'),
    close: () => invoke('win:close'),
    isMaximized: () => invoke('win:isMaximized'),
    onMaximized: (callback) => subscribe('win:maximized', callback),
  },
  config: {
    get: () => invoke('config:get'),
    save: (next) => invoke('config:save', next),
    reset: () => invoke('config:reset'),
  },
  dialog: {
    pickFolder: (options) => invoke('dialog:pickFolder', options),
    pickFile: (options) => invoke('dialog:pickFile', options),
  },
  system: {
    hardware: (force) => invoke('system:hardware', force),
    checkUpdate: (force) => invoke('system:update', force),
  },
  install: {
    validate: (payload) => invoke('install:validate', payload),
    autoDetect: (folder) => invoke('install:autoDetect', folder),
    runConfigure: () => invoke('install:runConfigure'),
    writeGameDir: () => invoke('install:writeGameDir'),
  },
  launch: {
    start: (profileId, options) => invoke('launch:start', profileId, options),
    stop: () => invoke('launch:stop'),
    status: () => invoke('launch:status'),
    onEvent: (callback) => subscribe('launch:event', callback),
  },
  tools: {
    cacheStats: () => invoke('tools:cacheStats'),
    clearCache: () => invoke('tools:clearCache'),
    nvProfile: (mb) => invoke('tools:nvProfile', mb),
    zipLogs: () => invoke('tools:zipLogs'),
    iniList: () => invoke('tools:iniList'),
    iniRead: (file) => invoke('tools:iniRead', file),
    iniWrite: (file, text) => invoke('tools:iniWrite', file, text),
    logsList: () => invoke('tools:logsList'),
    logRead: (file) => invoke('tools:logRead', file),
    modsList: () => invoke('tools:modsList'),
    modToggle: (name, enabled) => invoke('tools:modToggle', name, enabled),
    backupList: () => invoke('tools:backupList'),
    backupCreate: () => invoke('tools:backupCreate'),
    backupRestore: (file) => invoke('tools:backupRestore', file),
    backupDelete: (file) => invoke('tools:backupDelete', file),
    exitCodes: () => invoke('tools:exitCodes'),
  },
  onTrayLaunch: (callback) => subscribe('tray:launch', callback),
});
