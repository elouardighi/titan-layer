#!/usr/bin/env python3
"""
TITAN LAYER - remote PC control primitives for the phone monitor.

Everything here is stdlib + ctypes + the project's own ``titan_layer.hardware``
telemetry (which already speaks PDH for CPU/RAM/GPU).  No third-party modules.

Capabilities:
    sample()            live CPU / RAM / GPU / disk gauges
    procs()             top processes by working set
    windows()           visible top-level windows (for "what is open")
    focus(hwnd)         bring a window to the front
    screenshot_png()    one frame of the primary display, downscaled, PNG
    click(nx, ny, btn)  move + click at normalised coordinates
    key(name)           press one key / key combo (enter, esc, alt+tab, media...)
    type_text(text)     type arbitrary unicode text into the focused window
    lock()              lock the workstation

The benchmark never touches any of this; it only reads counters.
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import struct
import subprocess
import sys
import threading
import time
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from titan_layer import hardware as hw  # noqa: E402

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32

try:  # crisp pixels on scaled displays, best effort
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:  # noqa: BLE001
    try:
        user32.SetProcessDPIAware()
    except Exception:  # noqa: BLE001
        pass

SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN = 76, 77
SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 78, 79

SRCCOPY = 0x00CC0020
HALFTONE = 4
DIB_RGB_COLORS = 0

VK = {
    "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B, "space": 0x20,
    "backspace": 0x08, "tab": 0x09, "delete": 0x2E, "insert": 0x2D,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "win": 0x5B, "windows": 0x5B, "alt": 0x12, "ctrl": 0x11, "control": 0x11,
    "shift": 0x10, "f5": 0x74, "f11": 0x7A,
    "play": 0xB3, "pause": 0xB3, "next": 0xB0, "prev": 0xB1,
    "mute": 0xAD, "voldown": 0xAE, "volup": 0xAF,
    "sleep": 0x5F,
}

MEDIA = {"play": 0xB3, "pause": 0xB3, "next": 0xB0, "prev": 0xB1,
         "mute": 0xAD, "voldown": 0xAE, "volup": 0xAF}


# ---------------------------------------------------------------------------
# live gauges
# ---------------------------------------------------------------------------
class Sampler:
    """One shared Telemetry thread so every poll reads the same sample."""

    def __init__(self) -> None:
        self.tel = None
        self._lock = threading.Lock()
        self._started = False
        self._prev_cpu = None
        self._prev_t = 0.0
        self.last_procs_ts = 0.0
        self._procs: list[dict] = []

    def _ensure(self) -> None:
        if self._started:
            return
        with self._lock:
            if self._started:
                return
            self.tel = hw.Telemetry(disk_letter="C", interval=1.0)
            self.tel.start()
            self._prev_cpu = hw._process_cpu_times()
            self._prev_t = time.time()
            # Give PDH one collection cycle so the first /api/pc response is real.
            time.sleep(1.2)
            self._started = True

    def cpu_percent(self) -> float:
        cur = hw._process_cpu_times()
        now = time.time()
        pct = 0.0
        if cur and self._prev_cpu:
            dt = max(now - self._prev_t, 1e-6)
            total = cur[0] - self._prev_cpu[0]
            idle = cur[1] - self._prev_cpu[1]
            if total > 0:
                pct = max(0.0, min(100.0, 100.0 * (1.0 - idle / total)))
        self._prev_cpu, self._prev_t = cur, now
        return round(pct, 1)

    def sample(self) -> dict:
        self._ensure()
        s = self.tel.last if self.tel else None
        mem = hw.available_ram()
        cpu = hw.cpu_info()
        disk = hw.disk_info("C")
        gpu = {}
        if s is not None:
            gpu = {
                "vram_gib": round(s.vram_dedicated_bytes / (1024 ** 3), 2),
                "vram_proc_gib": round(s.vram_process_bytes / (1024 ** 3), 2),
                "util": round(s.gpu_util_percent, 1),
                "disk_read_mbs": round(s.disk_read_bps / 1e6, 2),
                "disk_write_mbs": round(s.disk_write_bps / 1e6, 2),
                "disk_queue": round(s.disk_queue, 2),
                "pages_in_s": round(s.pages_input_per_sec),
            }
        # total VRAM (Vulkan report; stable)
        vram_total_gib = 0.0
        try:
            from . import engine as _engine
            devs = hw.vulkan_devices(_engine.VENDOR_DIR)
            if devs:
                vram_total_gib = round(devs[0].get("vram_total_mib", 0) / 1024, 2)
        except Exception:  # noqa: BLE001
            pass
        if not vram_total_gib:
            vram_total_gib = 16.0
        if not gpu:
            gpu = {"vram_gib": 0.0, "vram_proc_gib": 0.0, "util": 0.0,
                   "disk_read_mbs": 0.0, "disk_write_mbs": 0.0, "disk_queue": 0.0, "pages_in_s": 0}
        gpu["vram_total_gib"] = vram_total_gib
        return {
            "ts": time.time(),
            "cpu": {"percent": self.cpu_percent(), "cores": cpu.get("physical_cores"),
                    "logical": cpu.get("logical_processors"), "model": cpu.get("model")},
            "ram": {"used_gib": round((mem["total_bytes"] - mem["available_bytes"]) / 1024 ** 3, 2),
                    "total_gib": round(mem["total_bytes"] / 1024 ** 3, 2),
                    "percent": mem.get("load_percent"),
                    "pagefile_free_gib": round(mem["available_pagefile_bytes"] / 1024 ** 3, 1)},
            "gpu": gpu,
            "disk": {"free_gib": round(disk["free_bytes"] / 1024 ** 3, 1),
                     "total_gib": round(disk["total_bytes"] / 1024 ** 3, 1)},
        }

    def procs(self, top: int = 14) -> list[dict]:
        now = time.time()
        if now - self.last_procs_ts < 2.0 and self._procs:
            return self._procs[:top]
        out = procs_raw()
        self._procs, self.last_procs_ts = out, now
        return out[:top]


_SAMPLER = Sampler()


def sampler() -> Sampler:
    return _SAMPLER


# ---------------------------------------------------------------------------
# processes and windows
# ---------------------------------------------------------------------------
def procs_raw() -> list[dict]:
    try:
        r = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True,
                           text=True, timeout=20, creationflags=0x08000000)
    except (OSError, subprocess.SubprocessError):
        return []
    rows: list[dict] = []
    for line in r.stdout.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) < 5:
            continue
        name, pid, mem = parts[0].strip('"'), parts[1], parts[4]
        try:
            kb = int(mem.replace(",", "").replace(" K", "").replace("K", "").strip())
        except ValueError:
            kb = 0
        rows.append({"name": name, "pid": int(pid) if pid.isdigit() else 0,
                     "mem_mb": round(kb / 1024, 1)})
    rows.sort(key=lambda x: x["mem_mb"], reverse=True)
    return rows


WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)


def windows(limit: int = 24) -> list[dict]:
    found: list[dict] = []

    def cb(hwnd, _lparam):
        try:
            if not user32.IsWindowVisible(hwnd):
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if n <= 0:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            title = buf.value.strip()
            if not title or title in ("Program Manager", "Windows Input Experience"):
                return True
            pid = wt.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            found.append({"hwnd": int(hwnd), "title": title[:90], "pid": int(pid.value)})
        except Exception:  # noqa: BLE001
            pass
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return found[:limit]


def focus(hwnd: int) -> bool:
    try:
        user32.ShowWindow(wt.HWND(hwnd), 9)  # SW_RESTORE
        return bool(user32.SetForegroundWindow(wt.HWND(hwnd)))
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------------------
# screenshot
# ---------------------------------------------------------------------------
def screen_size() -> tuple[int, int]:
    w = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN) or user32.GetSystemMetrics(0)
    h = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN) or user32.GetSystemMetrics(1)
    return int(w), int(h)


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
                ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


def _png(width: int, height: int, rows: list[bytes]) -> bytes:
    raw = b"".join(b"\x00" + r for r in rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def screenshot_png(max_w: int = 900, quality: int = 6) -> bytes:
    sw, sh = screen_size()
    if sw <= 0 or sh <= 0:
        raise RuntimeError("cannot read screen size")
    scale = min(1.0, max_w / float(sw))
    tw, th = max(1, int(sw * scale)), max(1, int(sh * scale))

    src = user32.GetDC(None)
    if not src:
        raise RuntimeError("GetDC failed")
    mem = gdi32.CreateCompatibleDC(src)
    bmp = gdi32.CreateCompatibleBitmap(src, tw, th)
    old = gdi32.SelectObject(mem, bmp)
    try:
        gdi32.SetStretchBltMode(mem, HALFTONE)
        ok = gdi32.StretchBlt(mem, 0, 0, tw, th, src, 0, 0, sw, sh, SRCCOPY)
        if not ok:
            raise RuntimeError("StretchBlt failed")
        stride = tw * 4
        buf = ctypes.create_string_buffer(stride * th)
        bi = BITMAPINFO()
        bi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bi.bmiHeader.biWidth = tw
        bi.bmiHeader.biHeight = -th
        bi.bmiHeader.biPlanes = 1
        bi.bmiHeader.biBitCount = 32
        bi.bmiHeader.biCompression = 0
        if gdi32.GetDIBits(mem, bmp, 0, th, buf, ctypes.byref(bi), DIB_RGB_COLORS) == 0:
            raise RuntimeError("GetDIBits failed")
        data = buf.raw
        rows = []
        for y in range(th):
            row = data[y * stride:(y + 1) * stride]
            rows.append(b"".join(row[i:i + 3][::-1] for i in range(0, stride, 4)))
        return _png(tw, th, rows)
    finally:
        gdi32.SelectObject(mem, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem)
        user32.ReleaseDC(None, src)


# ---------------------------------------------------------------------------
# input
# ---------------------------------------------------------------------------
MOUSEEVENTF = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010),
               "middle": (0x0020, 0x0040)}


def click(nx: float, ny: float, button: str = "left", double: bool = False) -> dict:
    w, h = screen_size()
    x, y = int(max(0.0, min(1.0, nx)) * w), int(max(0.0, min(1.0, ny)) * h)
    user32.SetCursorPos(x, y)
    down, up = MOUSEEVENTF.get(button, MOUSEEVENTF["left"])
    user32.mouse_event(down, 0, 0, 0, 0)
    user32.mouse_event(up, 0, 0, 0, 0)
    if double:
        time.sleep(0.05)
        user32.mouse_event(down, 0, 0, 0, 0)
        user32.mouse_event(up, 0, 0, 0, 0)
    return {"x": x, "y": y, "button": button}


def key(combo: str) -> dict:
    """combo like 'enter', 'alt+tab', 'ctrl+w', 'win+d', 'volup'."""
    parts = [p.strip().lower() for p in str(combo).split("+") if p.strip()]
    if not parts:
        return {"ok": False, "error": "empty combo"}
    codes = []
    for p in parts:
        if p in MEDIA and len(parts) == 1:
            codes.append(MEDIA[p])
        elif len(p) == 1:
            codes.append(ord(p.upper()))
        elif p in VK:
            codes.append(VK[p])
        else:
            return {"ok": False, "error": f"unknown key {p!r}"}
    for c in codes:
        user32.keybd_event(c, 0, 0, 0)
    for c in reversed(codes):
        user32.keybd_event(c, 0, 0x0002, 0)
    return {"ok": True, "combo": "+".join(parts)}


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


INPUT_KEYBOARD = 1
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_KEYUP = 0x0002


def type_text(text: str) -> dict:
    text = (text or "")[:2000]
    if not text:
        return {"ok": False, "error": "empty text"}
    n = 0
    for ch in text:
        if ch == "\n":
            key("enter")
            continue
        scan = ord(ch)
        for flags in (KEYEVENTF_UNICODE, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP):
            inp = INPUT(type=INPUT_KEYBOARD)
            inp.u.ki = KEYBDINPUT(0, scan, flags, 0, None)
            user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
            n += 1
        time.sleep(0.004)
    return {"ok": True, "chars": len(text)}


PROCESS_TERMINATE = 0x0001


def kill(pid: int) -> dict:
    h = kernel32.OpenProcess(PROCESS_TERMINATE, False, int(pid))
    if not h:
        return {"ok": False, "error": "OpenProcess failed (need admin?)"}
    try:
        if not kernel32.TerminateProcess(h, 1):
            return {"ok": False, "error": "TerminateProcess failed"}
    finally:
        kernel32.CloseHandle(h)
    return {"ok": True, "pid": int(pid)}


def lock() -> dict:
    return {"ok": bool(user32.LockWorkStation())}


def volume(action: str) -> dict:
    vk = {"up": MEDIA["volup"], "down": MEDIA["voldown"], "mute": MEDIA["mute"],
          "play": MEDIA["play"], "next": MEDIA["next"], "prev": MEDIA["prev"]}.get(action)
    if not vk:
        return {"ok": False, "error": "unknown action"}
    presses = 4 if action in ("up", "down") else 1
    for _ in range(presses):
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, 0x0002, 0)
        time.sleep(0.03)
    return {"ok": True, "action": action}
