// Electron Preload Script
// Runs in a privileged context to expose safe APIs to the renderer

import { contextBridge, ipcRenderer } from 'electron';

// Define types for exposed APIs
export interface ElectronAPI {
  // Hardware detection
  getHardwareReport: () => Promise<HardwareReport | null>;
  
  // VM management
  createVM: (config: VMConfig) => Promise<{ success: boolean; error?: string }>;
  startVM: (vmId: string) => Promise<{ success: boolean; state?: VMState; error?: string }>;
  stopVM: (vmId: string) => Promise<{ success: boolean; error?: string }>;
  pauseVM: (vmId: string) => Promise<{ success: boolean; error?: string }>;
  getVMList: () => Promise<VMListItem[]>;
  getVMConfig: (vmId: string) => Promise<VMConfig | null>;
  deleteVM: (vmId: string) => Promise<{ success: boolean; error?: string }>;
  
  // File operations
  importISO: () => Promise<string | null>;
  selectStorageLocation: () => Promise<string | null>;
  
  // Console
  openConsole: (vmId: string) => Promise<{ success: boolean; error?: string }>;
  
  // Logging
  log: (level: string, message: string) => void;
  
  // Event listeners
  onHardwareReport: (callback: (report: HardwareReport) => void) => void;
  onVMStateChanged: (callback: (vmId: string, state: VMState) => void) => void;
}

// Expose protected methods to renderer process
contextBridge.exposeInMainWorld('hypercore', {
  // Hardware
  getHardwareReport: () => ipcRenderer.invoke('get-hardware-report'),
  
  // VM Management
  createVM: (config: VMConfig) => ipcRenderer.invoke('create-vm', config),
  startVM: (vmId: string) => ipcRenderer.invoke('start-vm', vmId),
  stopVM: (vmId: string) => ipcRenderer.invoke('stop-vm', vmId),
  pauseVM: (vmId: string) => ipcRenderer.invoke('pause-vm', vmId),
  getVMList: () => ipcRenderer.invoke('get-vm-list'),
  getVMConfig: (vmId: string) => ipcRenderer.invoke('get-vm-config', vmId),
  deleteVM: (vmId: string) => ipcRenderer.invoke('delete-vm', vmId),
  
  // File operations
  importISO: () => ipcRenderer.invoke('import-iso'),
  selectStorageLocation: () => ipcRenderer.invoke('select-storage-location'),
  
  // Console
  openConsole: (vmId: string) => ipcRenderer.invoke('open-console', vmId),
  
  // Logging
  log: (level: string, message: string) => ipcRenderer.send('log', level, message),
  
  // Event listeners
  onHardwareReport: (callback: (report: HardwareReport) => void) => {
    ipcRenderer.on('hardware-report', (event, report) => callback(report));
  },
  onVMStateChanged: (callback: (vmId: string, state: VMState) => void) => {
    ipcRenderer.on('vm-state-changed', (event, vmId, state) => callback(vmId, state));
  },
} as ElectronAPI);

// Type declarations for window
declare global {
  interface Window {
    hypercore: ElectronAPI;
  }
}
