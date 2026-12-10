'use strict';

const { runPowerShell, parseJson } = require('./util');

const HARDWARE_SCRIPT = `
$ErrorActionPreference = 'SilentlyContinue'
$ProgressPreference = 'SilentlyContinue'
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$cs = Get-CimInstance Win32_ComputerSystem
$os = Get-CimInstance Win32_OperatingSystem
$gpus = @(Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion, AdapterRAM, VideoProcessor, PNPDeviceID)
$battery = @(Get-CimInstance Win32_Battery)
$vram = @{}
Get-ChildItem 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Class\\{4d36e968-e325-11ce-bfc1-08002be10318}' -ErrorAction SilentlyContinue | ForEach-Object {
  $p = Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue
  if ($p.'HardwareInformation.qwMemorySize') {
    $key = if ($p.DriverDesc) { $p.DriverDesc } else { $_.PSChildName }
    if ($key) { $vram[$key] = $p.'HardwareInformation.qwMemorySize' }
  }
}
[pscustomobject]@{
  cpu = @{ name = $cpu.Name; cores = $cpu.NumberOfCores; threads = $cpu.NumberOfLogicalProcessors }
  ramTotal = [int64]$cs.TotalPhysicalMemory
  ramFree = [int64]$os.FreePhysicalMemory * 1024
  os = @{ caption = $os.Caption; version = $os.Version; build = $os.BuildNumber }
  gpus = $gpus
  vram = $vram
  battery = ($battery.Count -gt 0)
} | ConvertTo-Json -Depth 6 -Compress
`;

let hardwareCache = { at: 0, value: null };
let updateCache = { at: 0, value: null };

function vendorOf(name) {
  if (/nvidia|geforce|rtx|gtx|quadro/i.test(name)) return 'NVIDIA';
  if (/amd|radeon|ati/i.test(name)) return 'AMD';
  if (/intel|arc|iris|uhd/i.test(name)) return 'Intel';
  if (/qualcomm|adreno/i.test(name)) return 'Qualcomm';
  return 'Other';
}

function recommendationFor(gpu, isLaptop, ramGB) {
  const notes = [];
  const vram = gpu ? gpu.vramGB : 0;
  const vendor = gpu ? gpu.vendor : 'Other';
  let profile = 'series-s';
  let heapMb = null;

  if (vendor === 'NVIDIA') {
    heapMb = vram >= 15.5 ? 2048 : 1024;
    profile = vram >= 15.5 ? 'series-x' : 'series-s';
    notes.push(
      vram >= 15.5
        ? 'Plenty of VRAM: Series X launch profile with 2 GB shader heap.'
        : 'Keep the shader heap at 1 GB and use the Series S profile to stay inside budget.',
    );
  } else if (vendor === 'AMD') {
    profile = 'series-s';
    notes.push('AMD GPUs are sensitive to stale DXIL — clear the shader cache after every larp.exe update.');
    if (vram >= 15.5) notes.push('You can try Series X after a clean cache rebuild if frame pacing looks stable.');
  } else {
    profile = 'series-s';
    notes.push('Unknown vendor: start with the Series S profile and raise streaming budgets one step at a time.');
  }

  if (vram > 0 && vram < 7.5) notes.push('Less than 8 GB VRAM: set stream_budget to 2000 and keep output at 1080p.');
  if (isLaptop) notes.push('Laptop detected: force bin\\larp.exe to High Performance in Windows Graphics settings.');
  if (ramGB && ramGB < 16) notes.push('Under 16 GB system RAM: close background apps before shader compilation finishes.');
  if (vendor === 'NVIDIA' && vram >= 15.5) notes.push('Optional: MFG unlocker only on RTX 30-series when the game reports DLSS FG unavailable.');

  return { profile, heapMb, notes };
}

async function hardware(force = false) {
  const now = Date.now();
  if (!force && hardwareCache.value && now - hardwareCache.at < 60_000) return hardwareCache.value;

  const result = await runPowerShell(HARDWARE_SCRIPT, { timeout: 25_000 });
  const raw = parseJson(result.stdout);
  if (!raw) {
    return {
      ok: false,
      error: result.error || 'Could not read hardware information.',
      scannedAt: new Date().toISOString(),
    };
  }

  const vramMap = raw.vram && typeof raw.vram === 'object' ? raw.vram : {};
  const gpus = (Array.isArray(raw.gpus) ? raw.gpus : raw.gpus ? [raw.gpus] : [])
    .filter((gpu) => gpu && gpu.Name && !/microsoft basic|remote display|virtual/i.test(gpu.Name))
    .map((gpu) => {
      const fromRegistry = Number(vramMap[gpu.Name]);
      const fromWmi = Number(gpu.AdapterRAM);
      const bytes = Number.isFinite(fromRegistry) && fromRegistry > 0
        ? fromRegistry
        : Number.isFinite(fromWmi) && fromWmi > 0 && fromWmi < 0xffffffff
          ? fromWmi
          : 0;
      return {
        name: String(gpu.Name).trim(),
        driver: gpu.DriverVersion ? String(gpu.DriverVersion) : '',
        vramBytes: bytes,
        vramGB: bytes > 0 ? Math.round((bytes / 1024 ** 3) * 10) / 10 : 0,
        vendor: vendorOf(gpu.Name),
      };
    })
    .sort((a, b) => b.vramGB - a.vramGB);

  const ramTotal = Number(raw.ramTotal) || 0;
  const ramFree = Number(raw.ramFree) || 0;
  const isLaptop = !!raw.battery;
  const primary = gpus[0] || null;

  const value = {
    ok: true,
    scannedAt: new Date().toISOString(),
    cpu: {
      name: raw.cpu?.name ? String(raw.cpu.name).trim() : 'Unknown CPU',
      cores: Number(raw.cpu?.cores) || 0,
      threads: Number(raw.cpu?.threads) || 0,
    },
    ram: {
      totalGB: ramTotal ? Math.round((ramTotal / 1024 ** 3) * 10) / 10 : 0,
      freeGB: ramFree ? Math.round((ramFree / 1024 ** 3) * 10) / 10 : 0,
    },
    os: {
      caption: raw.os?.caption || 'Windows',
      version: raw.os?.version || '',
      build: raw.os?.build || '',
    },
    gpus,
    primaryGpu: primary,
    isLaptop,
    recommendation: recommendationFor(primary, isLaptop, ramTotal / 1024 ** 3),
  };

  hardwareCache = { at: now, value };
  return value;
}

async function checkUpdate(force = false) {
  const now = Date.now();
  if (!force && updateCache.value && now - updateCache.at < 5 * 60_000) return updateCache.value;

  try {
    const response = await fetch('https://api.github.com/repos/gamingwithhomie/larp/releases/latest', {
      headers: {
        Accept: 'application/vnd.github+json',
        'User-Agent': 'Titan-Launcher',
      },
      signal: AbortSignal.timeout(12_000),
    });
    if (!response.ok) throw new Error(`GitHub responded ${response.status}`);
    const data = await response.json();
    const value = {
      ok: true,
      checkedAt: new Date().toISOString(),
      tag: data.tag_name || '',
      name: data.name || data.tag_name || 'Latest release',
      url: data.html_url || 'https://github.com/gamingwithhomie/larp/releases/latest',
      publishedAt: data.published_at || '',
      prerelease: !!data.prerelease,
      notes: String(data.body || '').slice(0, 4000),
      assets: Array.isArray(data.assets)
        ? data.assets.map((asset) => ({
            name: asset.name,
            size: asset.size,
            downloads: asset.download_count,
            url: asset.browser_download_url,
          }))
        : [],
    };
    updateCache = { at: now, value };
    return value;
  } catch (error) {
    return {
      ok: false,
      checkedAt: new Date().toISOString(),
      error: error instanceof Error ? error.message : String(error),
      url: 'https://github.com/gamingwithhomie/larp/releases/latest',
    };
  }
}

module.exports = { hardware, checkUpdate };
