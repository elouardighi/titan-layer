// Electron Main Process - HyperCore Gaming
// This is the privileged process that manages the native service communication

import { app, BrowserWindow, ipcMain, dialog, Menu } from 'electron';
import * as path from 'path';
import * as child_process from 'child_process';
import * as fs from 'fs';
import { HardwareReport, VMConfig, VMState, GPUPassthroughMode, NetworkMode, OSType } from '../types';

let mainWindow: BrowserWindow | null = null;
let serviceProcess: child_process.ChildProcess | null = null;

// Service communication
const SERVICE_PATH = path.join(__dirname, '..', 'service', 'hypercore-service.exe');

/**
 * Initialize the native service
 */
function initializeService() {
  try {
    serviceProcess = child_process.spawn(SERVICE_PATH);
    
    serviceProcess.stdout?.on('data', (data) => {
      const output = data.toString();
      console.log('Service output:', output);
      
      // Parse JSON responses from service
      try {
        const json = JSON.parse(output);
        if (json.type === 'hardware_report') {
          mainWindow?.webContents.send('hardware-report', json.data);
        }
      } catch (e) {
        // Not JSON, log as info
        console.log('Service info:', output);
      }
    });
    
    serviceProcess.stderr?.on('data', (data) => {
      console.error('Service error:', data.toString());
    });
    
    serviceProcess.on('exit', (code) => {
      console.log(`Service exited with code ${code}`);
      serviceProcess = null;
    });
    
    return true;
  } catch (error) {
    console.error('Failed to start service:', error);
    return false;
  }
}

/**
 * Send request to service and get response
 */
function sendToService<T>(command: string, data?: any): Promise<T> {
  return new Promise((resolve, reject) => {
    if (!serviceProcess) {
      reject(new Error('Service not running'));
      return;
    }
    
    const message = JSON.stringify({ command, data });
    
    // Send to service via stdin
    serviceProcess.stdin?.write(message + '\n');
    
    // Set timeout for response
    const timeout = setTimeout(() => {
      reject(new Error('Service timeout'));
    }, 30000);
    
    // Handle response (simplified - in production use proper IPC)
    const responseHandler = (data: Buffer) => {
      try {
        const response = JSON.parse(data.toString());
        clearTimeout(timeout);
        resolve(response);
      } catch (e) {
        reject(new Error('Invalid response from service'));
      }
    };
    
    // One-time listener for this response
    serviceProcess.stdout?.once('data', responseHandler);
  });
}

/**
 * Create the main window
 */
function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    minWidth: 1200,
    minHeight: 800,
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, 'preload.js'),
    },
    icon: path.join(__dirname, '..', 'assets', 'icon.png'),
    backgroundColor: '#1a1a2e',
    titleBarStyle: 'hiddenInset',
  });
  
  // Load the app
  mainWindow.loadFile(path.join(__dirname, '..', 'index.html'));
  
  // Open DevTools in development
  if (process.env.NODE_ENV === 'development') {
    mainWindow.webContents.openDevTools();
  }
  
  mainWindow.on('closed', () => {
    mainWindow = null;
  });
}

/**
 * Create application menu
 */
function createMenu() {
  const template: any = [
    {
      label: 'File',
      submenu: [
        {
          label: 'New Virtual Machine',
          accelerator: 'CmdOrCtrl+N',
          click: () => {
            mainWindow?.webContents.send('menu-new-vm');
          },
        },
        { type: 'separator' },
        {
          label: 'Hardware Scan',
          accelerator: 'CmdOrCtrl+H',
          click: async () => {
            try {
              const report = await sendToService<HardwareReport>('scan_hardware');
              console.log('Hardware scan result:', report);
            } catch (error) {
              console.error('Hardware scan failed:', error);
            }
          },
        },
        { type: 'separator' },
        {
          label: 'Exit',
          accelerator: 'CmdOrCtrl+Q',
          click: () => app.quit(),
        },
      ],
    },
    {
      label: 'VM',
      submenu: [
        {
          label: 'Start',
          accelerator: 'CmdOrCtrl+S',
          click: () => {
            mainWindow?.webContents.send('menu-start-vm');
          },
        },
        {
          label: 'Stop',
          accelerator: 'CmdOrCtrl+W',
          click: () => {
            mainWindow?.webContents.send('menu-stop-vm');
          },
        },
        { type: 'separator' },
        {
          label: 'Pause',
          click: () => {
            mainWindow?.webContents.send('menu-pause-vm');
          },
        },
        {
          label: 'Resume',
          click: () => {
            mainWindow?.webContents.send('menu-resume-vm');
          },
        },
      ],
    },
    {
      label: 'View',
      submenu: [
        {
          label: 'Reload',
          accelerator: 'CmdOrCtrl+R',
          click: () => mainWindow?.reload(),
        },
        {
          label: 'Toggle DevTools',
          accelerator: 'F12',
          click: () => {
            mainWindow?.webContents.toggleDevTools();
          },
        },
      ],
    },
    {
      label: 'Help',
      submenu: [
        {
          label: 'About',
          click: () => {
            dialog.showMessageBox(mainWindow!, {
              type: 'info',
              title: 'HyperCore Gaming',
              message: 'HyperCore Gaming v1.0.0',
              detail: 'Advanced Windows virtualization for gaming\n\n© 2024 HyperCore Team\n\nThis application allows you to run Windows VMs with GPU passthrough capabilities.',
              buttons: ['OK'],
            });
          },
        },
      ],
    },
  ];
  
  const menu = Menu.buildFromTemplate(template);
  Menu.setApplicationMenu(menu);
}

/**
 * IPC Handlers
 */
function setupIPC() {
  // Get hardware report
  ipcMain.handle('get-hardware-report', async () => {
    try {
      const report = await sendToService<HardwareReport>('scan_hardware');
      return report;
    } catch (error) {
      console.error('Failed to get hardware report:', error);
      return null;
    }
  });

  // Create new VM
  ipcMain.handle('create-vm', async (event, config: VMConfig) => {
    try {
      await sendToService<void>('create_vm', config);
      return { success: true };
    } catch (error) {
      console.error('Failed to create VM:', error);
      return { success: false, error: String(error) };
    }
  });

  // Start VM
  ipcMain.handle('start-vm', async (event, vmId: string) => {
    try {
      const state = await sendToService<VMState>('start_vm', { vmId });
      return { success: true, state };
    } catch (error) {
      console.error('Failed to start VM:', error);
      return { success: false, error: String(error) };
    }
  });

  // Stop VM
  ipcMain.handle('stop-vm', async (event, vmId: string) => {
    try {
      await sendToService<void>('stop_vm', { vmId });
      return { success: true };
    } catch (error) {
      console.error('Failed to stop VM:', error);
      return { success: false, error: String(error) };
    }
  });

  // Pause VM
  ipcMain.handle('pause-vm', async (event, vmId: string) => {
    try {
      await sendToService<void>('pause_vm', { vmId });
      return { success: true };
    } catch (error) {
      console.error('Failed to pause VM:', error);
      return { success: false, error: String(error) };
    }
  });

  // Get VM list
  ipcMain.handle('get-vm-list', async () => {
    try {
      // In production, scan the VM directory
      const dataDir = path.join(app.getPath('appData'), 'HyperCore Gaming', 'vms');
      
      if (!fs.existsSync(dataDir)) {
        return [];
      }
      
      const dirs = fs.readdirSync(dataDir)
        .filter((file) => {
          const stats = fs.statSync(path.join(dataDir, file));
          return stats.isDirectory();
        });
      
      return dirs;
    } catch (error) {
      console.error('Failed to get VM list:', error);
      return [];
    }
  });

  // Get VM configuration
  ipcMain.handle('get-vm-config', async (event, vmId: string) => {
    try {
      const dataDir = path.join(app.getPath('appData'), 'HyperCore Gaming', 'vms', vmId);
      const configPath = path.join(dataDir, 'config.json');
      
      if (!fs.existsSync(configPath)) {
        return null;
      }
      
      const config = JSON.parse(fs.readFileSync(configPath, 'utf-8'));
      return config;
    } catch (error) {
      console.error('Failed to get VM config:', error);
      return null;
    }
  });

  // Open console for VM
  ipcMain.handle('open-console', async (event, vmId: string) => {
    try {
      // In production, this would launch a VNC/RDP client
      dialog.showMessageBox(mainWindow!, {
        type: 'info',
        title: 'Console',
        message: 'VM Console',
        detail: `Console for VM: ${vmId}\n\nThis would open a VNC or RDP connection to the VM.`,
        buttons: ['OK'],
      });
      return { success: true };
    } catch (error) {
      console.error('Failed to open console:', error);
      return { success: false, error: String(error) };
    }
  });

  // Delete VM
  ipcMain.handle('delete-vm', async (event, vmId: string) => {
    try {
      const dataDir = path.join(app.getPath('appData'), 'HyperCore Gaming', 'vms', vmId);
      
      if (fs.existsSync(dataDir)) {
        fs.rmSync(dataDir, { recursive: true, force: true });
      }
      
      return { success: true };
    } catch (error) {
      console.error('Failed to delete VM:', error);
      return { success: false, error: String(error) };
    }
  });

  // Import ISO
  ipcMain.handle('import-iso', async () => {
    try {
      const result = await dialog.showOpenDialog(mainWindow!, {
        properties: ['openFile'],
        filters: [
          { name: 'ISO Files', extensions: ['iso'] },
        ],
      });
      
      if (!result.canceled && result.filePaths.length > 0) {
        return result.filePaths[0];
      }
      
      return null;
    } catch (error) {
      console.error('Failed to import ISO:', error);
      return null;
    }
  });

  // Select storage location
  ipcMain.handle('select-storage-location', async () => {
    try {
      const result = await dialog.showOpenDialog(mainWindow!, {
        properties: ['openDirectory'],
      });
      
      if (!result.canceled && result.filePaths.length > 0) {
        return result.filePaths[0];
      }
      
      return null;
    } catch (error) {
      console.error('Failed to select storage:', error);
      return null;
    }
  });

  // Log message
  ipcMain.on('log', (event, level: string, message: string) => {
    const timestamp = new Date().toISOString();
    console.log(`[${timestamp}] [${level}] ${message}`);
  });
}

/**
 * Application lifecycle
 */
app.whenReady().then(() => {
  console.log('HyperCore Gaming starting...');
  
  createMenu();
  createWindow();
  setupIPC();
  
  // Initialize service after a short delay
  setTimeout(() => {
    const serviceStarted = initializeService();
    if (!serviceStarted) {
      console.warn('Service failed to start, continuing without it');
    }
  }, 1000);
  
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});

// Graceful shutdown
process.on('SIGINT', () => {
  if (serviceProcess) {
    serviceProcess.kill('SIGINT');
  }
  app.exit(0);
});

process.on('SIGTERM', () => {
  if (serviceProcess) {
    serviceProcess.kill('SIGTERM');
  }
  app.exit(0);
});
