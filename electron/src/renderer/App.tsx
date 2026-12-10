import React, { useState, useEffect, useCallback } from 'react';
import { HardwareReport, CompatibilityLevel, VMConfig, VMState, GPUPassthroughMode } from '../../../types';

const App: React.FC = () => {
  const [hardwareReport, setHardwareReport] = useState<HardwareReport | null>(null);
  const [selectedTab, setSelectedTab] = useState<'dashboard' | 'create-vm' | 'compatibility'>('dashboard');
  const [showWizard, setShowWizard] = useState(false);
  const [vmList, setVmList] = useState<string[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    // Load hardware report on mount
    const loadHardwareReport = async () => {
      try {
        const report = await window.hypercore.getHardwareReport();
        if (report) {
          setHardwareReport(report);
        }
      } catch (error) {
        console.error('Failed to load hardware report:', error);
      } finally {
        setIsLoading(false);
      }
    };

    loadHardwareReport();

    // Load VM list
    const loadVMList = async () => {
      try {
        const list = await window.hypercore.getVMList();
        setVmList(list);
      } catch (error) {
        console.error('Failed to load VM list:', error);
      }
    };

    loadVMList();

    // Listen for hardware reports
    window.hypercore.onHardwareReport((report) => {
      setHardwareReport(report);
    });
  }, []);

  const handleCreateVM = () => {
    setShowWizard(true);
    setSelectedTab('create-vm');
  };

  const handleHardwareScan = async () => {
    setIsLoading(true);
    try {
      const report = await window.hypercore.getHardwareReport();
      if (report) {
        setHardwareReport(report);
      }
    } catch (error) {
      console.error('Hardware scan failed:', error);
    } finally {
      setIsLoading(false);
    }
  };

  const handleStartVM = async (vmId: string) => {
    try {
      const result = await window.hypercore.startVM(vmId);
      if (result.success) {
        console.log('VM started successfully');
      } else {
        console.error('Failed to start VM:', result.error);
      }
    } catch (error) {
      console.error('Error starting VM:', error);
    }
  };

  if (isLoading && !hardwareReport) {
    return (
      <div style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        height: '100vh',
        backgroundColor: '#1a1a2e',
        color: '#eaeaea'
      }}>
        <div>Loading HyperCore Gaming...</div>
      </div>
    );
  }

  return (
    <div className="dashboard">
      <header className="dashboard-header">
        <div className="dashboard-title">
          <span className="accent">HyperCore</span> Gaming
        </div>
        <div className="dashboard-actions">
          <button className="btn btn-secondary" onClick={handleHardwareScan} disabled={isLoading}>
            {isLoading ? 'Scanning...' : 'Scan Hardware'}
          </button>
          <button className="btn btn-primary" onClick={handleCreateVM}>
            + New Virtual Machine
          </button>
        </div>
      </header>

      <div className="dashboard-content">
        <aside className="dashboard-sidebar">
          <div className="hardware-stats">
            <div className="sidebar-section">
              <div className="sidebar-title">CPU</div>
              {hardwareReport && (
                <>
                  <div className="stat-card">
                    <div className="stat-label">Cores</div>
                    <div className="stat-value">{hardwareReport.cpu.cores} / {hardwareReport.cpu.threads}</div>
                    <div className="stat-bar">
                      <div className="stat-bar-fill" style={{ width: '45%' }}></div>
                    </div>
                  </div>
                </>
              )}
            </div>

            <div className="sidebar-section">
              <div className="sidebar-title">Memory</div>
              {hardwareReport && (
                <div className="stat-card">
                  <div className="stat-label">RAM</div>
                  <div className="stat-value">{(hardwareReport.memory.total_mb / 1024).toFixed(1)} GB</div>
                  <div className="stat-bar">
                    <div className="stat-bar-fill" style={{ width: `${(hardwareReport.memory.available_mb / hardwareReport.memory.total_mb) * 100}%` }}></div>
                  </div>
                </div>
              )}
            </div>

            <div className="sidebar-section">
              <div className="sidebar-title">GPU</div>
              {hardwareReport && hardwareReport.gpu.length > 0 && (
                <div className="stat-card">
                  <div className="stat-label">Graphics</div>
                  <div className="stat-value">{hardwareReport.gpu[0].model}</div>
                  <div className="stat-label" style={{ marginTop: '8px' }}>
                    VRAM: {(hardwareReport.gpu[0].adapter_ram / (1024 * 1024 * 1024)).toFixed(1)} GB
                  </div>
                </div>
              )}
            </div>
          </div>

          <div className="sidebar-section">
            <div className="sidebar-title">Virtual Machines</div>
            <div className="stat-card">
              <div className="stat-value">{vmList.length}</div>
              <div className="stat-label">Total VMs</div>
            </div>
          </div>
        </aside>

        <main className="dashboard-main">
          <div className="dashboard-tabs">
            <button
              className={`tab ${selectedTab === 'dashboard' ? 'active' : ''}`}
              onClick={() => setSelectedTab('dashboard')}
            >
              Dashboard
            </button>
            <button
              className={`tab ${selectedTab === 'create-vm' ? 'active' : ''}`}
              onClick={() => setSelectedTab('create-vm')}
            >
              Create VM
            </button>
            <button
              className={`tab ${selectedTab === 'compatibility' ? 'active' : ''}`}
              onClick={() => setSelectedTab('compatibility')}
            >
              Compatibility
            </button>
          </div>

          <div className="tab-content">
            {selectedTab === 'dashboard' && (
              <div className="vm-grid">
                {vmList.length === 0 ? (
                  <div style={{
                    gridColumn: '1 / -1',
                    textAlign: 'center',
                    padding: '60px 20px',
                    color: '#a0a0a0'
                  }}>
                    <h3 style={{ marginBottom: '16px' }}>No Virtual Machines</h3>
                    <p>Click "New Virtual Machine" to create your first VM</p>
                  </div>
                ) : (
                  vmList.map((vmId) => (
                    <div key={vmId} className="vm-card">
                      <div className="vm-card-header">
                        <div className="vm-card-title">{vmId}</div>
                        <div className="vm-card-status stopped">Stopped</div>
                      </div>
                      <div className="vm-card-body">
                        <div className="vm-spec">
                          <span className="vm-spec-label">OS</span>
                          <span className="vm-spec-value">Windows 11</span>
                        </div>
                        <div className="vm-spec">
                          <span className="vm-spec-label">CPU</span>
                          <span className="vm-spec-value">4 Cores</span>
                        </div>
                        <div className="vm-spec">
                          <span className="vm-spec-label">Memory</span>
                          <span className="vm-spec-value">8 GB</span>
                        </div>
                        <div className="vm-spec">
                          <span className="vm-spec-label">Storage</span>
                          <span className="vm-spec-value">50 GB</span>
                        </div>
                      </div>
                      <div className="vm-card-actions">
                        <button
                          className="btn btn-success"
                          onClick={() => handleStartVM(vmId)}
                        >
                          Start
                        </button>
                        <button className="btn btn-secondary btn-icon">
                          ▶
                        </button>
                        <button className="btn btn-secondary btn-icon">
                          ⚙
                        </button>
                        <button className="btn btn-danger btn-icon">
                          ✕
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            )}

            {selectedTab === 'create-vm' && (
              <CreateVMWizard
                onComplete={(vmConfig: VMConfig) => {
                  console.log('VM created:', vmConfig);
                  setShowWizard(false);
                  setSelectedTab('dashboard');
                }}
              />
            )}

            {selectedTab === 'compatibility' && hardwareReport && (
              <CompatibilityReport report={hardwareReport} />
            )}
          </div>
        </main>
      </div>

      {showWizard && (
        <CreateVMWizard
          onClose={() => setShowWizard(false)}
          onComplete={(vmConfig: VMConfig) => {
            console.log('VM created:', vmConfig);
            setShowWizard(false);
          }}
        />
      )}
    </div>
  );
};

// Create VM Wizard Component
interface CreateVMWizardProps {
  onComplete?: (config: VMConfig) => void;
  onClose?: () => void;
}

const CreateVMWizard: React.FC<CreateVMWizardProps> = ({ onComplete, onClose }) => {
  const [step, setStep] = useState(1);
  const [config, setConfig] = useState<Partial<VMConfig>>({
    name: '',
    os_type: 'Windows11',
    cpu_cores: 4,
    memory_mb: 8192,
    disk_size_gb: 50,
    network_mode: 'Nat',
    display_resolution: [1920, 1080],
    refresh_rate: 60,
    usb_passthrough: [],
  });

  const handleNext = () => {
    if (step < 4) {
      setStep(step + 1);
    } else {
      // Complete VM creation
      window.hypercore.createVM(config as VMConfig).then((result) => {
        if (result.success && onComplete) {
          onComplete(config as VMConfig);
        } else {
          console.error('Failed to create VM:', result.error);
        }
      });
    }
  };

  const handleBack = () => {
    if (step > 1) {
      setStep(step - 1);
    } else if (onClose) {
      onClose();
    }
  };

  const updateConfig = (updates: Partial<VMConfig>) => {
    setConfig({ ...config, ...updates });
  };

  const renderStepContent = () => {
    switch (step) {
      case 1:
        return (
          <BasicInfoStep config={config} updateConfig={updateConfig} />
        );
      case 2:
        return (
          <ResourcesStep config={config} updateConfig={updateConfig} />
        );
      case 3:
        return (
          <StorageStep config={config} updateConfig={updateConfig} />
        );
      case 4:
        return (
          <AdvancedStep config={config} updateConfig={updateConfig} />
        );
      default:
        return null;
    }
  };

  return (
    <div className="modal-overlay">
      <div className="modal">
        <div className="modal-header">
          <div className="modal-title">Create Virtual Machine</div>
          {onClose && (
            <button className="modal-close" onClick={onClose}>
              ×
            </button>
          )}
        </div>

        <div className="wizard">
          <div className="wizard-steps">
            {[1, 2, 3, 4].map((i) => (
              <div
                key={i}
                className={`wizard-step ${i === step ? 'active' : ''} ${i < step ? 'completed' : ''}`}
              >
                {i < step ? '✓' : i}
              </div>
            ))}
          </div>

          <div className="wizard-content">
            {renderStepContent()}
          </div>

          <div className="wizard-footer">
            <button className="btn btn-secondary" onClick={handleBack}>
              {step === 1 ? 'Cancel' : 'Back'}
            </button>
            <button className="btn btn-primary" onClick={handleNext}>
              {step === 4 ? 'Create VM' : 'Next'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

// Step 1: Basic Information
interface BasicInfoStepProps {
  config: Partial<VMConfig>;
  updateConfig: (updates: Partial<VMConfig>) => void;
}

const BasicInfoStep: React.FC<BasicInfoStepProps> = ({ config, updateConfig }) => (
  <div className="wizard-form">
    <div className="form-group">
      <label className="form-label">VM Name</label>
      <input
        type="text"
        className="form-input"
        placeholder="My Windows VM"
        value={config.name || ''}
        onChange={(e) => updateConfig({ name: e.target.value })}
      />
    </div>

    <div className="form-group">
      <label className="form-label">Operating System</label>
      <select
        className="form-select"
        value={config.os_type}
        onChange={(e) => updateConfig({ os_type: e.target.value as OSType })}
      >
        <option value="Windows11">Windows 11</option>
        <option value="Windows10">Windows 10</option>
        <option value="Linux">Linux</option>
      </select>
    </div>

    <div className="form-group">
      <label className="form-label">ISO Image</label>
      <div style={{ display: 'flex', gap: '12px' }}>
        <input
          type="text"
          className="form-input"
          placeholder="No ISO selected"
          readOnly
          value={config.name ? 'Selected' : ''}
        />
        <button className="btn btn-secondary">Browse</button>
      </div>
      <div className="form-hint">Select a Windows installation ISO</div>
    </div>
  </div>
);

// Step 2: Resources
interface ResourcesStepProps {
  config: Partial<VMConfig>;
  updateConfig: (updates: Partial<VMConfig>) => void;
}

const ResourcesStep: React.FC<ResourcesStepProps> = ({ config, updateConfig }) => (
  <div className="wizard-form">
    <div className="form-group">
      <label className="form-label">CPU Cores: {config.cpu_cores || 4}</label>
      <input
        type="range"
        min="1"
        max={16}
        value={config.cpu_cores || 4}
        onChange={(e) => updateConfig({ cpu_cores: parseInt(e.target.value) })}
        style={{ width: '100%' }}
      />
    </div>

    <div className="form-group">
      <label className="form-label">Memory: {(config.memory_mb || 8192) / 1024} GB</label>
      <input
        type="range"
        min="1024"
        max={16384}
        step="512"
        value={config.memory_mb || 8192}
        onChange={(e) => updateConfig({ memory_mb: parseInt(e.target.value) })}
        style={{ width: '100%' }}
      />
    </div>

    <div className="form-group gpu-assignment">
      <label className="form-label">GPU Assignment</label>
      <select
        className="form-select"
        value="VirtualAcceleration"
        onChange={() => {}}
        disabled
      >
        <option value="VirtualAcceleration">Virtual Acceleration (Recommended)</option>
        <option value="Dedicated">Dedicated GPU (Experimental)</option>
        <option value="Partition">GPU Partitioning (Limited)</option>
      </select>
      <div className="form-hint">GPU passthrough requires specific hardware support</div>
    </div>

    <div className="form-group">
      <label className="form-label">Display Resolution</label>
      <select
        className="form-select"
        value={`${config.display_resolution?.[0] || 1920}x${config.display_resolution?.[1] || 1080}`}
        onChange={(e) => {
          const [width, height] = e.target.value.split('x').map(Number);
          updateConfig({ display_resolution: [width, height] });
        }}
      >
        <option value="1280x720">1280x720 (720p)</option>
        <option value="1920x1080">1920x1080 (1080p)</option>
        <option value="2560x1440">2560x1440 (1440p)</option>
        <option value="3840x2160">3840x2160 (4K)</option>
      </select>
    </div>
  </div>
);

// Step 3: Storage
interface StorageStepProps {
  config: Partial<VMConfig>;
  updateConfig: (updates: Partial<VMConfig>) => void;
}

const StorageStep: React.FC<StorageStepProps> = ({ config, updateConfig }) => (
  <div className="wizard-form">
    <div className="form-group">
      <label className="form-label">Disk Size: {config.disk_size_gb || 50} GB</label>
      <input
        type="range"
        min="20"
        max={500}
        step="10"
        value={config.disk_size_gb || 50}
        onChange={(e) => updateConfig({ disk_size_gb: parseInt(e.target.value) })}
        style={{ width: '100%' }}
      />
    </div>

    <div className="form-group">
      <label className="form-label">Storage Type</label>
      <select
        className="form-select"
        value="Dynamic"
        onChange={() => {}}
      >
        <option value="Dynamic">Dynamic (grows as needed)</option>
        <option value="Fixed">Fixed size (better performance)</option>
      </select>
    </div>

    <div className="form-group">
      <label className="form-label">Storage Location</label>
      <input
        type="text"
        className="form-input"
        placeholder="Select storage location"
        readOnly
      />
      <div className="form-hint">Use SSD or NVMe for best performance</div>
    </div>
  </div>
);

// Step 4: Advanced Settings
interface AdvancedStepProps {
  config: Partial<VMConfig>;
  updateConfig: (updates: Partial<VMConfig>) => void;
}

const AdvancedStep: React.FC<AdvancedStepProps> = ({ config, updateConfig }) => (
  <div className="wizard-form">
    <div className="form-group">
      <label className="form-label">Network Mode</label>
      <select
        className="form-select"
        value={config.network_mode}
        onChange={(e) => updateConfig({ network_mode: e.target.value as NetworkMode })}
      >
        <option value="Nat">NAT (Default)</option>
        <option value="Bridged">Bridged (Direct to network)</option>
        <option value="HostOnly">Host-only</option>
      </select>
    </div>

    <div className="form-group">
      <label className="form-label">USB Passthrough</label>
      <div className="form-hint">Select USB devices to pass through to the VM</div>
      <div style={{ marginTop: '8px', padding: '12px', backgroundColor: '#0f3460', borderRadius: '6px' }}>
        No USB devices selected
      </div>
    </div>

    <div className="form-group">
      <label className="form-label">Audio Device</label>
      <select className="form-select" defaultValue="">
        <option value="">Default (Auto-select)</option>
        <option value="auto">Auto</option>
      </select>
    </div>

    <div className="form-group">
      <label className="form-label">
        Refresh Rate: {config.refresh_rate || 60} Hz
      </label>
      <input
        type="range"
        min="60"
        max={240}
        step={60}
        value={config.refresh_rate || 60}
        onChange={(e) => updateConfig({ refresh_rate: parseInt(e.target.value) })}
        style={{ width: '100%' }}
      />
      <div className="form-hint">Higher refresh rates require better GPU support</div>
    </div>
  </div>
);

// Compatibility Report Component
interface CompatibilityReportProps {
  report: HardwareReport;
}

const CompatibilityReport: React.FC<CompatibilityReportProps> = ({ report }) => {
  const compatibilityClass = `compatibility-level ${report.compatibility_level.toLowerCase().replace(/_/g, '-')}`;

  return (
    <div className="compatibility-report">
      <div className="compatibility-header">
        <div className="modal-title">Hardware Compatibility Report</div>
        <div className={compatibilityClass}>
          {report.compatibility_level.replace(/_/g, ' ')}
        </div>
      </div>

      <div className="report-section">
        <div className="report-title">CPU</div>
        <div className="report-grid">
          <div className="report-item">
            <div className="report-item-label">Model</div>
            <div className="report-item-value">{report.cpu.model}</div>
          </div>
          <div className="report-item">
            <div className="report-item-label">Cores / Threads</div>
            <div className="report-item-value">{report.cpu.cores} / {report.cpu.threads}</div>
          </div>
          <div className="report-item">
            <div className="report-item-label">Virtualization</div>
            <div className="report-item-value" style={{ color: report.cpu.virtualization_supported ? '#4caf50' : '#f44336' }}>
              {report.cpu.virtualization_supported ? 'Supported ✓' : 'Not Supported ✗'}
            </div>
          </div>
          <div className="report-item">
            <div className="report-item-label">SLAT</div>
            <div className="report-item-value" style={{ color: report.cpu.slat_supported ? '#4caf50' : '#f44336' }}>
              {report.cpu.slat_supported ? 'Supported ✓' : 'Not Supported ✗'}
            </div>
          </div>
          <div className="report-item">
            <div className="report-item-label">AVIC</div>
            <div className="report-item-value" style={{ color: report.cpu.avic_supported ? '#4caf50' : '#f44336' }}>
              {report.cpu.avic_supported ? 'Supported ✓' : 'Not Supported ✗'}
            </div>
          </div>
        </div>
      </div>

      <div className="report-section">
        <div className="report-title">GPU</div>
        {report.gpu.map((gpu, index) => (
          <div key={index} className="report-grid">
            <div className="report-item">
              <div className="report-item-label">Model</div>
              <div className="report-item-value">{gpu.model}</div>
            </div>
            <div className="report-item">
              <div className="report-item-label">VRAM</div>
              <div className="report-item-value">{(gpu.adapter_ram / (1024 * 1024 * 1024)).toFixed(1)} GB</div>
            </div>
            <div className="report-item">
              <div className="report-item-label">Driver Version</div>
              <div className="report-item-value">{gpu.driver_version}</div>
            </div>
            <div className="report-item">
              <div className="report-item-label">GPU Passthrough</div>
              <div className="report-item-value" style={{ color: gpu.gpu_passthrough_supported ? '#4caf50' : '#ff9800' }}>
                {gpu.gpu_passthrough_supported ? 'Supported ✓' : 'Not Available ⚠'}
              </div>
            </div>
            <div className="report-item">
              <div className="report-item-label">GPU Partitioning</div>
              <div className="report-item-value" style={{ color: gpu.gpu_partitioning_supported ? '#4caf50' : '#ff9800' }}>
                {gpu.gpu_partitioning_supported ? 'Supported ✓' : 'Not Available ⚠'}
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="report-section">
        <div className="report-title">Virtualization Support</div>
        <div className="report-grid">
          <div className="report-item">
            <div className="report-item-label">Hypervisor Running</div>
            <div className="report-item-value" style={{ color: report.virtualization_support.hypervisor_running ? '#4caf50' : '#f44336' }}>
              {report.virtualization_support.hypervisor_running ? 'Yes ✓' : 'No ✗'}
            </div>
          </div>
          <div className="report-item">
            <div className="report-item-label">Windows Hypervisor Platform</div>
            <div className="report-item-value" style={{ color: report.virtualization_support.whp_available ? '#4caf50' : '#f44336' }}>
              {report.virtualization_support.whp_available ? 'Available ✓' : 'Not Available ✗'}
            </div>
          </div>
          <div className="report-item">
            <div className="report-item-label">IOMMU</div>
            <div className="report-item-value" style={{ color: report.virtualization_support.iommu_enabled ? '#4caf50' : '#ff9800' }}>
              {report.virtualization_support.iommu_enabled ? 'Enabled ✓' : 'Not Enabled ⚠'}
            </div>
          </div>
          <div className="report-item">
            <div className="report-item-label">AMD-V / VT-x</div>
            <div className="report-item-value" style={{ color: report.virtualization_support.amd_v || report.virtualization_support.intel_vt_x ? '#4caf50' : '#f44336' }}>
              {(report.virtualization_support.amd_v || report.virtualization_support.intel_vt_x) ? 'Available ✓' : 'Not Available ✗'}
            </div>
          </div>
        </div>
      </div>

      {report.warnings.length > 0 && (
        <div className="warnings">
          <div className="report-title">Warnings</div>
          {report.warnings.map((warning, index) => (
            <div key={index} className="warning-item">
              <div className="warning-icon">⚠</div>
              <div className="warning-text">{warning}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export default App;
