"""
Real hardware telemetry for TITAN LAYER.

Everything here is measured: Windows PDH counters for GPU adapter memory,
per-process dedicated VRAM, GPU engine utilisation, disk throughput and
available RAM, plus the Vulkan device properties reported by llama.cpp.

No value is estimated from advertising material.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass, asdict, field

PDH_FMT_DOUBLE = 0x00000200
PDH_MORE_DATA = -1073738816  # 0x800007C0 as signed LONG
ERROR_SUCCESS = 0


class PDH_FMT_COUNTERVALUE(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("longValue", ctypes.c_long),
                    ("doubleValue", ctypes.c_double),
                    ("largeValue", ctypes.c_longlong),
                    ("AnsiStringValue", ctypes.c_char_p),
                    ("WideStringValue", ctypes.c_wchar_p)]

    _fields_ = [("CStatus", wt.DWORD), ("u", _U)]


class PDH_FMT_COUNTERVALUE_ITEM_W(ctypes.Structure):
    _fields_ = [("szName", wt.LPWSTR), ("FmtValue", PDH_FMT_COUNTERVALUE)]


class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wt.DWORD), ("dwMemoryLoad", wt.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class PDHQuery:
    """One PDH query holding several counters, collected as one sample."""

    def __init__(self):
        self.pdh = ctypes.WinDLL("pdh.dll")
        self.pdh.PdhOpenQueryW.argtypes = [wt.LPCWSTR, ctypes.c_size_t, ctypes.POINTER(ctypes.c_void_p)]
        self.pdh.PdhAddEnglishCounterW.argtypes = [ctypes.c_void_p, wt.LPCWSTR, ctypes.c_size_t,
                                                   ctypes.POINTER(ctypes.c_void_p)]
        self.pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
        self.pdh.PdhGetFormattedCounterArrayW.argtypes = [
            ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.POINTER(wt.DWORD),
            ctypes.POINTER(PDH_FMT_COUNTERVALUE_ITEM_W)]
        self.pdh.PdhGetFormattedCounterValue.argtypes = [
            ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD), ctypes.POINTER(PDH_FMT_COUNTERVALUE)]
        self.query = ctypes.c_void_p()
        if self.pdh.PdhOpenQueryW(None, 0, ctypes.byref(self.query)) != ERROR_SUCCESS:
            raise OSError("PdhOpenQuery failed")
        self.handles: dict[str, ctypes.c_void_p] = {}
        self.last_error: dict[str, str] = {}

    def add(self, name: str, path: str) -> bool:
        h = ctypes.c_void_p()
        rc = self.pdh.PdhAddEnglishCounterW(self.query, path, 0, ctypes.byref(h))
        if rc != ERROR_SUCCESS:
            self.last_error[name] = f"0x{rc & 0xFFFFFFFF:08x}"
            return False
        self.handles[name] = h
        return True

    def collect(self) -> None:
        self.pdh.PdhCollectQueryData(self.query)

    def value(self, name: str) -> float | None:
        h = self.handles.get(name)
        if h is None:
            return None
        fmt = wt.DWORD(0)
        val = PDH_FMT_COUNTERVALUE()
        rc = self.pdh.PdhGetFormattedCounterValue(h, PDH_FMT_DOUBLE, ctypes.byref(fmt), ctypes.byref(val))
        if rc != ERROR_SUCCESS or val.CStatus != 0:
            return None
        return float(val.u.doubleValue)

    def array(self, name: str) -> list[tuple[str, float]]:
        h = self.handles.get(name)
        if h is None:
            return []
        size = wt.DWORD(0)
        count = wt.DWORD(0)
        rc = self.pdh.PdhGetFormattedCounterArrayW(h, PDH_FMT_DOUBLE, ctypes.byref(size),
                                                   ctypes.byref(count), None)
        if rc == ERROR_SUCCESS:
            return []
        buf = ctypes.create_string_buffer(size.value)
        items = ctypes.cast(buf, ctypes.POINTER(PDH_FMT_COUNTERVALUE_ITEM_W))
        rc = self.pdh.PdhGetFormattedCounterArrayW(h, PDH_FMT_DOUBLE, ctypes.byref(size),
                                                   ctypes.byref(count), items)
        if rc != ERROR_SUCCESS:
            return []
        out = []
        for i in range(count.value):
            it = items[i]
            if it.FmtValue.CStatus == 0:
                out.append((it.szName or "", float(it.FmtValue.u.doubleValue)))
        return out

    def close(self) -> None:
        try:
            self.pdh.PdhCloseQuery(self.query)
        except Exception:  # noqa: BLE001
            pass


def available_ram() -> dict:
    ms = MEMORYSTATUSEX()
    ms.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
    return {
        "total_bytes": ms.ullTotalPhys,
        "available_bytes": ms.ullAvailPhys,
        "total_pagefile_bytes": ms.ullTotalPageFile,
        "available_pagefile_bytes": ms.ullAvailPageFile,
        "load_percent": ms.dwMemoryLoad,
    }


def cpu_info() -> dict:
    return {
        "logical_processors": os.cpu_count() or 1,
        "physical_cores": max(1, (os.cpu_count() or 2) // 2),
        "model": _cpu_name(),
    }


_CPU_NAME: str | None = None


def _cpu_name() -> str:
    global _CPU_NAME
    if _CPU_NAME:
        return _CPU_NAME
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            _CPU_NAME = str(winreg.QueryValueEx(k, "ProcessorNameString")[0]).strip()
    except Exception:  # noqa: BLE001
        _CPU_NAME = os.environ.get("PROCESSOR_IDENTIFIER", "unknown CPU")
    return _CPU_NAME


def vulkan_devices(llama_bin_dir: str) -> list[dict]:
    """Parse `llama-cli --list-devices` for the real Vulkan adapter list."""
    exe = os.path.join(llama_bin_dir, "llama-cli.exe")
    if not os.path.exists(exe):
        return []
    try:
        p = subprocess.run([exe, "--list-devices"], cwd=llama_bin_dir, capture_output=True,
                           text=True, timeout=60, creationflags=0x08000000)
        out = (p.stdout or "") + (p.stderr or "")
    except Exception:  # noqa: BLE001
        return []
    devs = []
    for line in out.splitlines():
        m = re.match(r"\s*(\w+)\s*:\s*(.+?)\s*\((\d+)\s*MiB,\s*(\d+)\s*MiB free\)", line)
        if m:
            devs.append({"id": m.group(1), "name": m.group(2),
                         "vram_total_mib": int(m.group(3)), "vram_free_mib": int(m.group(4))})
    return devs


@dataclass
class Sample:
    ts: float
    vram_dedicated_bytes: int = 0
    vram_process_bytes: int = 0
    gpu_util_percent: float = 0.0
    ram_total_bytes: int = 0
    ram_available_bytes: int = 0
    ram_used_bytes: int = 0
    disk_read_bps: float = 0.0
    disk_write_bps: float = 0.0
    disk_queue: float = 0.0
    pages_input_per_sec: float = 0.0
    cpu_percent: float = 0.0
    disk_letter: str = "C"


class Telemetry:
    """
    Samples Windows counters on a background thread.  A wildcard GPU counter is
    filtered down to the adapter and to llama-server's process.
    """

    def __init__(self, disk_letter: str = "C", interval: float = 1.0):
        self.interval = interval
        self.disk_letter = disk_letter
        self.lock = threading.Lock()
        self.last: Sample = Sample(ts=time.time(), ram_total_bytes=available_ram()["total_bytes"],
                                   ram_available_bytes=available_ram()["available_bytes"])
        self.history: list[Sample] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.proc_pid: int | None = None
        self.counter_status: dict = {}

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="titan-telemetry", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _build_query(self) -> PDHQuery:
        q = PDHQuery()
        d = self.disk_letter
        q.add("gpu_mem", r"\GPU Adapter Memory(*)\Dedicated Usage")
        q.add("gpu_proc", r"\GPU Process Memory(*)\Dedicated Usage")
        q.add("gpu_util", r"\GPU Engine(*)\Utilization Percentage")
        q.add("disk_read", rf"\LogicalDisk({d}:)\Disk Read Bytes/sec")
        q.add("disk_write", rf"\LogicalDisk({d}:)\Disk Write Bytes/sec")
        q.add("disk_queue", rf"\LogicalDisk({d}:)\Avg. Disk Queue Length")
        # Hard page faults = pages that had to be read from disk (not soft faults).
        q.add("pages_input", r"\Memory\Pages Input/sec")
        q.collect()
        self.counter_status = {k: ("ok" if k in q.handles else "unavailable")
                               for k in ("gpu_mem", "gpu_proc", "gpu_util", "disk_read",
                                         "disk_write", "disk_queue", "pages_input")}
        return q

    def _run(self) -> None:
        q = self._build_query()
        prev_cpu = _process_cpu_times()
        prev_t = time.time()
        while not self._stop.wait(self.interval):
            try:
                q.collect()
                now = time.time()
                mem = available_ram()
                s = Sample(ts=now)
                s.ram_total_bytes = mem["total_bytes"]
                s.ram_available_bytes = mem["available_bytes"]
                s.ram_used_bytes = mem["total_bytes"] - mem["available_bytes"]

                gpu_mem = 0.0
                for name, val in q.array("gpu_mem"):
                    if "luid" in name.lower() or "phys" in name.lower():
                        gpu_mem += val
                s.vram_dedicated_bytes = int(gpu_mem)

                proc = 0.0
                pid = self.proc_pid
                for name, val in q.array("gpu_proc"):
                    if pid and f"pid_{pid}_" in name:
                        proc += val
                s.vram_process_bytes = int(proc)

                util = 0.0
                for name, val in q.array("gpu_util"):
                    low = name.lower()
                    if "luid" in low or "phys" in low:
                        util += val
                s.gpu_util_percent = min(100.0, util)

                s.disk_read_bps = q.value("disk_read") or 0.0
                s.disk_write_bps = q.value("disk_write") or 0.0
                s.disk_queue = q.value("disk_queue") or 0.0
                s.pages_input_per_sec = q.value("pages_input") or 0.0
                s.disk_letter = self.disk_letter

                cur_cpu = _process_cpu_times()
                dt = max(now - prev_t, 1e-6)
                if prev_cpu is not None and cur_cpu is not None:
                    tot0, idle0 = prev_cpu
                    tot1, idle1 = cur_cpu
                    busy = (tot1 - tot0) - (idle1 - idle0)
                    total = tot1 - tot0
                    s.cpu_percent = 100.0 * busy / total if total > 0 else 0.0
                prev_cpu, prev_t = cur_cpu, now

                with self.lock:
                    self.last = s
                    self.history.append(s)
                    if len(self.history) > 3600:
                        del self.history[:600]
            except Exception as e:  # noqa: BLE001
                with self.lock:
                    self.last_error = str(e)  # type: ignore[attr-defined]

    def snapshot(self) -> dict:
        with self.lock:
            s = asdict(self.last)
        s["counters"] = self.counter_status
        return s


def _process_cpu_times():
    try:
        idle = wt.FILETIME()
        kernel = wt.FILETIME()
        user = wt.FILETIME()
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel),
                                                     ctypes.byref(user)):
            return None
        to_int = lambda ft: (ft.dwHighDateTime << 32) | ft.dwLowDateTime  # noqa: E731
        total = to_int(kernel) + to_int(user)
        return (total, to_int(idle))
    except Exception:  # noqa: BLE001
        return None


def disk_info(letter: str = "C") -> dict:
    free = total = 0
    try:
        free_b = ctypes.c_ulonglong(0)
        total_b = ctypes.c_ulonglong(0)
        ctypes.windll.kernel32.GetDiskFreeSpaceExW(
            ctypes.c_wchar_p(f"{letter}:\\"),
            ctypes.byref(free_b), ctypes.byref(total_b), None)
        free, total = free_b.value, total_b.value
    except Exception:  # noqa: BLE001
        pass
    return {"drive": f"{letter}:", "free_bytes": free, "total_bytes": total}


def nvme_info() -> list[dict]:
    """Physical disk model/bus via PowerShell CIM (cached by caller)."""
    try:
        p = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-PhysicalDisk | Select-Object FriendlyName,MediaType,BusType,Size | ConvertTo-Json -Compress"],
            capture_output=True, text=True, timeout=30, creationflags=0x08000000)
        import json
        data = json.loads(p.stdout or "[]")
        if isinstance(data, dict):
            data = [data]
        return data
    except Exception:  # noqa: BLE001
        return []
