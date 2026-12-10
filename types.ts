// Type definitions for HyperCore Gaming

export interface HardwareReport {
  cpu: CPUDetection;
  gpu: GPUDetection[];
  memory: MemoryDetection;
  virtualization_support: VirtualizationSupport;
  compatibility_level: CompatibilityLevel;
  warnings: string[];
}

export interface CPUDetection {
  vendor: string;
  model: string;
  cores: number;
  threads: number;
  virtualization_supported: boolean;
  slat_supported: boolean;
  avic_supported: boolean;
}

export interface GPUDetection {
  vendor: string;
  model: string;
  adapter_ram: number;
  driver_version: string;
  pci_address: string;
  gpu_passthrough_supported: boolean;
  gpu_partitioning_supported: boolean;
  iommu_group?: number;
}

export interface MemoryDetection {
  total_mb: number;
  available_mb: number;
  large_pages_supported: boolean;
}

export interface VirtualizationSupport {
  whp_available: boolean;
  hyper_v_available: boolean;
  hypervisor_running: boolean;
  iommu_enabled: boolean;
  amd_v: boolean;
  intel_vt_x: boolean;
  amd_vt_d: boolean;
  intel_vt_d_support: boolean;
}

export enum CompatibilityLevel {
  FullySupported = 'FullySupported',
  PartiallySupported = 'PartiallySupported',
  Unsupported = 'Unsupported',
  RequiresConfiguration = 'RequiresConfiguration',
}

export interface VMConfig {
  id: string;
  name: string;
  os_type: OSType;
  cpu_cores: number;
  cpu_threads_per_core: number;
  memory_mb: number;
  storage_path: string;
  disk_size_gb: number;
  gpu_assignment?: GPUAssignment;
  network_mode: NetworkMode;
  usb_passthrough: string[];
  audio_device?: string;
  display_resolution: [number, number];
  refresh_rate: number;
}

export enum OSType {
  Windows10 = 'Windows10',
  Windows11 = 'Windows11',
  Linux = 'Linux',
  Other = 'Other',
}

export interface GPUAssignment {
  pci_address: string;
  mode: GPUPassthroughMode;
  partition_size_mb?: number;
  vram_reserved_mb?: number;
}

export enum GPUPassthroughMode {
  Partition = 'Partition',
  Dedicated = 'Dedicated',
  VirtualAcceleration = 'VirtualAcceleration',
}

export enum NetworkMode {
  Nat = 'Nat',
  Bridged = 'Bridged',
  HostOnly = 'HostOnly',
  Internal = 'Internal',
}

export enum VMState {
  NotCreated = 'NotCreated',
  Created = 'Created',
  Starting = 'Starting',
  Running = 'Running',
  Paused = 'Paused',
  Stopping = 'Stopping',
  Stopped = 'Stopped',
  Error = 'Error',
}

// Renderer process IPC types
export interface VMListItem {
  id: string;
  name: string;
  state: VMState;
  os_type: OSType;
  cpu_cores: number;
  memory_mb: number;
  storage_path: string;
}
