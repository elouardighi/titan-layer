// TITAN LAYER preload (v1.0.1 shell) - minimal, safe bridge.
const { contextBridge } = require('electron');

contextBridge.exposeInMainWorld('titan', {
  versions: {
    electron: process.versions.electron || '',
    chrome: process.versions.chrome || '',
    app: '1.0.1',
  },
});
