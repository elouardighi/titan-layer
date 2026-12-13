"""
TITAN LAYER engine supervisor.

The numerical kernels are llama.cpp's (Vulkan + CPU), which already implements
the Qwen3.5-MoE hybrid SSM/attention graph (`qwen35moe`).  TITAN owns the
lifecycle: configuration, launch, readiness, log-derived load accounting,
health, crash recovery and measured per-request statistics.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
import urllib.request
from dataclasses import dataclass, asdict, field
from typing import Any

from . import hardware

ROOT = os.environ.get("TITAN_ROOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENDOR_DIR = os.path.join(ROOT, "vendor", "llama.cpp", "b13016")
DATA_DIR = os.path.join(ROOT, "data")
LOG_DIR = os.path.join(DATA_DIR, "logs")
MODEL_DIR = os.path.join(ROOT, "models")
REPACK_DIR = os.path.join(MODEL_DIR, "titan")
MODEL_NAME = "qwen3.5-35b-a3b-q4_k_m"
MODEL_ID = "qwen3.5-35b-a3b-titan"


def model_path() -> str:
    """Resolve the active model file, honouring a user-selected override.

    The dashboard lets the operator switch between installed GGUFs.  The chosen
    filename is persisted in ``active-model.txt`` next to the weights so the
    choice survives restarts.  Falls back to the packaged default.
    """
    override_file = os.path.join(REPACK_DIR, "active-model.txt")
    if os.path.isfile(override_file):
        try:
            with open(override_file, "r", encoding="utf-8") as f:
                name = f.read().strip()
            candidate = os.path.join(REPACK_DIR, name)
            if name and os.path.isfile(candidate):
                return candidate
        except OSError:
            pass
    return os.path.join(REPACK_DIR, f"{MODEL_NAME}.gguf")


def inventory_path() -> str:
    return os.path.join(REPACK_DIR, f"{MODEL_NAME}.inventory.json")


@dataclass
class ServerConfig:
    ctx_size: int = 32768
    n_gpu_layers: int = 99
    n_cpu_moe: int = 0
    cache_type_k: str = "q8_0"
    cache_type_v: str = "q8_0"
    flash_attn: bool = True
    batch_size: int = 2048
    ubatch_size: int = 512
    threads: int = 8
    threads_batch: int = 8
    parallel: int = 1
    # Speculative decoding / built-in MTP (Qwen4 nextn head).
    spec_type: str = ""              # "" (off) | "draft-mtp" | "ngram-mod" ...
    spec_draft_n_max: int = 0        # tokens drafted per step (2-3 is the useful range)
    spec_draft_n_min: int = 0        # min draft tokens before verification (0 = auto)
    spec_draft_p_min: float = -1.0
    backend_sampling: bool = False   # --backend-sampling (-bs): GPU sampling, +~10% tg measured
    no_mmap: bool = False
    mlock: bool = False
    swa_full: bool = False
    defrag_thold: float = -1.0
    fit: bool = False
    moe_cache_mib: int = 0
    moe_cache_cpu_share: float = 0.0
    load_mode: str = "auto"          # auto | none | mmap | mlock | mmap+mlock | dio
    # TITAN process-path tuning, applied to the spawned llama-server post-launch
    # (not llama.cpp flags). All default OFF until A/B-measured at 32K:
    pin_physical_cores: bool = False   # affinity: one SMT thread per physical core
    proc_priority: str = ""            # "" | above_normal | high
    lock_working_set_gib: float = 0.0  # SetProcessWorkingSetSizeEx minimum WS GiB (0=off)
    # Qwen4 ships per-layer embedding tables that are far larger than RAM.
    # "on" keeps them on disk and reads only the touched rows instead of
    # letting the page cache pull the whole table into system memory.
    lazy_mode: str = "on"            # auto | on | off
    # llama.cpp's host prompt cache defaults to 8192 MiB, which on a 16 GiB
    # machine is most of the free RAM. 0 disables it; -1 means unlimited.
    cache_ram_mib: int = 0
    log_verbosity: int = 3
    port: int = 1235
    host: str = "127.0.0.1"
    extra_args: list[str] = field(default_factory=list)

    def to_args(self, model: str) -> list[str]:
        args = [
            "-m", model,
            "--host", self.host,
            "--port", str(self.port),
            "-c", str(self.ctx_size),
            "-b", str(self.batch_size),
            "-ub", str(self.ubatch_size),
            "-ngl", str(self.n_gpu_layers),
            "-t", str(self.threads),
            "--threads-batch", str(self.threads_batch),
            "-np", str(self.parallel),
            "-ctk", self.cache_type_k,
            "-ctv", self.cache_type_v,
            "--jinja",
            "--metrics",
            "--slots",
            "--no-webui",
            "-lv", str(self.log_verbosity),
            "--fit", "on" if self.fit else "off",
        ]
        if self.spec_type:
            args += ["--spec-type", self.spec_type]
            if self.spec_draft_n_max > 0:
                args += ["--spec-draft-n-max", str(self.spec_draft_n_max)]
            if getattr(self, "spec_draft_n_min", 0) > 0:
                args += ["--spec-draft-n-min", str(self.spec_draft_n_min)]
            if self.spec_draft_p_min >= 0:
                args += ["--spec-draft-p-min", str(self.spec_draft_p_min)]
        if getattr(self, "backend_sampling", False):
            args += ["--backend-sampling"]
        if self.n_cpu_moe > 0:
            args += ["-ncmoe", str(self.n_cpu_moe)]
        if self.moe_cache_mib > 0:
            args += ["--moe-cache-mib", str(self.moe_cache_mib)]
            if self.moe_cache_cpu_share > 0:
                args += ["--moe-cache-cpu-share", str(self.moe_cache_cpu_share)]
        if self.load_mode and self.load_mode != "auto":
            args += ["-lm", self.load_mode]
        if self.lazy_mode and self.lazy_mode != "auto":
            args += ["--lazy-mode", self.lazy_mode]
        if self.cache_ram_mib >= 0:
            args += ["--cache-ram", str(self.cache_ram_mib)]
        if self.flash_attn:
            args += ["-fa", "on"]
        if self.no_mmap:
            args.append("--no-mmap")
        if self.mlock:
            args.append("--mlock")
        if self.swa_full:
            args.append("--swa-full")
        if self.defrag_thold >= 0:
            args += ["--defrag-thold", str(self.defrag_thold)]
        args += self.extra_args
        return args

    def to_dict(self) -> dict:
        return asdict(self)


_RE_OFFLOAD = re.compile(r"offloaded (\d+)/(\d+) layers to GPU")
_RE_OFFLOAD_CPU = re.compile(r"offloaded (\d+)/(\d+) layers to CPU")
_RE_BUF = re.compile(r"load_tensors: (\S+) model buffer size\s*=\s*([\d.]+) MiB")
_RE_KV = re.compile(r"(KV self size|KV buffer size)\s*=\s*([\d.]+) MiB")
_RE_LOADTIME = re.compile(r"load time\s*=\s*([\d.]+) ms")
_RE_NCTX = re.compile(r"n_ctx\s*=\s*(\d+)")
_RE_QWEN = re.compile(r"arch\s*=\s*(\S+)")
_RE_PARAMS = re.compile(r"model params\s*=\s*([\d.]+) ([BM])")
_RE_SIZE = re.compile(r"model size\s*=\s*([\d.]+) ([BM])iB")
_RE_BOS = re.compile(r"BOS token.*?(\d+)")

# llama.cpp log lines that deserve to surface in the UI
_ERROR_HINTS = ("error", "failed", "out of memory", "abort", "assert")


class EngineError(RuntimeError):
    pass


def _win_terminate_pid(pid: int, timeout: float = 8.0) -> bool:
    """Terminate a Windows process by pid (TerminateProcess), sparing our own tree."""
    import ctypes
    if pid <= 0 or pid == os.getpid():
        return False
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(0x0001, False, int(pid))  # PROCESS_TERMINATE
    if not h:
        return False
    try:
        return bool(k32.TerminateProcess(h, 1))
    finally:
        k32.CloseHandle(h)


def kill_orphan_llama_servers(exclude_pids: set[int] | None = None, log=None) -> list[int]:
    """Terminate every lingering llama-server.exe except `exclude_pids`.

    Two servers on the same port or in the same page cache both steal VRAM
    and pollute the OS file cache (measured: retrieval1 pp collapsed from
    ~290 to ~50 when an orphan survived a gateway restart). Safe to call
    before warmup and before spawning a new server.
    """
    exclude = set(exclude_pids or set())
    if exclude:
        pass
    killed: list[int] = []
    try:
        ps = (
            "$ErrorActionPreference='SilentlyContinue';"
            "Get-CimInstance Win32_Process -Filter \"Name='llama-server.exe'\" | "
            "ForEach-Object { $_.ProcessId }"
        )
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True, text=True, timeout=30,
            creationflags=0x08000000,
        )
        for tok in (out.stdout or "").split():
            try:
                pid = int(tok.strip())
            except ValueError:
                continue
            if pid in exclude or pid == os.getpid():
                continue
            if _win_terminate_pid(pid):
                killed.append(pid)
                if log:
                    log("engine.orphan_killed", {"pid": pid})
    except Exception as e:  # noqa: BLE001
        if log:
            log("engine.orphan_scan_failed", {"error": str(e)[:200]})
    return killed


def _physical_core_mask() -> int:
    """Affinity mask with one logical processor per physical core (group 0).

    On this 8c/16t CPU the default scheduler can place two of llama.cpp's
    8 worker threads on SMT siblings of one core (measured: -tb 16 hurt,
    SMT contention). One thread per physical core removes that pairing.
    """
    import ctypes

    class _Info(ctypes.Structure):
        # SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX, ProcessorCore branch.
        # NOTE: on this Windows build ProcessorMask sits at offset 32
        # (verified by raw dump: per-core masks 0x3, 0xC, 0x30, ...).
        _fields_ = [("Relationship", ctypes.c_uint32),
                    ("Size", ctypes.c_uint32),
                    ("Flags", ctypes.c_uint8),
                    ("_pad", ctypes.c_ubyte * 23),
                    ("ProcessorMask", ctypes.c_size_t)]

    k32 = ctypes.windll.kernel32
    needed = ctypes.c_uint32(0)
    k32.GetLogicalProcessorInformationEx(0, None, ctypes.byref(needed))  # RelationProcessorCore
    if not needed.value:
        return 0
    buf = ctypes.create_string_buffer(needed.value)
    if not k32.GetLogicalProcessorInformationEx(0, buf, ctypes.byref(needed)):
        return 0
    mask = 0
    seen = 0
    off, total = 0, needed.value
    while off + ctypes.sizeof(_Info) <= total:
        info = _Info.from_buffer_copy(buf.raw[off:off + ctypes.sizeof(_Info)])
        if info.Size < ctypes.sizeof(_Info):
            break
        if info.Relationship == 0 and info.ProcessorMask:  # RelationProcessorCore
            if seen & info.ProcessorMask:  # overlap -> layout mismatch, refuse
                return 0
            seen |= info.ProcessorMask
            mask |= info.ProcessorMask & -info.ProcessorMask  # lowest logical of the core
        off += info.Size if info.Size else ctypes.sizeof(_Info)
    return mask


def _apply_proc_tuning(pid: int, cfg: ServerConfig, log=None) -> dict:
    """Apply affinity/priority/working-set tuning to a spawned llama-server.

    Best-effort: every step is logged and failures never abort the launch.
    """
    out: dict[str, Any] = {}
    if not (cfg.pin_physical_cores or cfg.proc_priority or cfg.lock_working_set_gib > 0):
        return out
    import ctypes

    k32 = ctypes.windll.kernel32
    PROCESS_SET_INFORMATION = 0x0200
    PROCESS_QUERY_INFORMATION = 0x0400
    h = k32.OpenProcess(PROCESS_SET_INFORMATION | PROCESS_QUERY_INFORMATION, False, int(pid))
    if not h:
        if log:
            log("engine.proc_tuning_failed", {"pid": pid, "step": "open"})
        return out
    try:
        if cfg.pin_physical_cores:
            mask = _physical_core_mask()
            ok = bool(mask) and bool(k32.SetProcessAffinityMask(h, ctypes.c_size_t(mask)))
            out["affinity_mask"] = f"0x{mask:x}" if mask else None
            out["affinity_ok"] = bool(ok)
        prio = {"above_normal": 0x00000080, "high": 0x00000100}.get((cfg.proc_priority or "").lower())
        if prio:
            out["priority_ok"] = bool(k32.SetPriorityClass(h, prio))
        if cfg.lock_working_set_gib > 0:
            gib = ctypes.c_size_t(int(cfg.lock_working_set_gib * 1024 ** 3))
            out["ws_lock_ok"] = bool(k32.SetProcessWorkingSetSizeEx(h, gib, gib, 0))
    except Exception as e:  # noqa: BLE001
        out["error"] = str(e)[:200]
    finally:
        k32.CloseHandle(h)
    if log:
        log("engine.proc_tuning", {"pid": pid, **out})
    return out


class Engine:
    def __init__(self, log: Any = None):
        self.cfg = ServerConfig()
        self.proc: subprocess.Popen | None = None
        self.state = "stopped"           # stopped|starting|ready|loading|error
        self.log_path: str | None = None
        self.load_report: dict = {}
        self.started_at: float | None = None
        self.last_error: str | None = None
        self.telemetry: hardware.Telemetry | None = None
        self._lock = threading.RLock()
        self._log = log or (lambda *a, **k: None)
        self.recent_log: list[str] = []
        self._monitor: threading.Thread | None = None

    # ---------------------------------------------------------------- status
    @property
    def ready(self) -> bool:
        return self.state == "ready" and self.proc is not None and self.proc.poll() is None

    def status(self) -> dict:
        return {
            "state": self.state,
            "ready": self.ready,
            "pid": self.proc.pid if self.proc and self.proc.poll() is None else None,
            "started_at": self.started_at,
            "uptime_s": round(time.time() - self.started_at, 1) if self.started_at else 0,
            "model": model_path(),
            "config": self.cfg.to_dict(),
            "load_report": self.load_report,
            "last_error": self.last_error,
            "log": self.log_path,
            "port": self.cfg.port,
        }

    # ---------------------------------------------------------------- launch
    def start(self, cfg: ServerConfig | None = None) -> dict:
        with self._lock:
            if cfg is not None:
                if self.proc and self.proc.poll() is None:
                    if cfg.to_dict() == self.cfg.to_dict():
                        return {"ok": True, "already_running": True, "status": self.status()}
                    # a different configuration was requested: restart, never reuse
                    self._log("engine.restart", {"reason": "config changed"})
                    self.stop()
                    time.sleep(1.5)
                self.cfg = cfg
            if self.proc and self.proc.poll() is None:
                return {"ok": True, "already_running": True, "status": self.status()}
            # Orphan hygiene: an orphaned llama-server from a previous gateway
            # would compete for the port/VRAM/page cache. Kill every instance
            # that is not the process we are about to (re)spawn.
            kill_orphan_llama_servers(exclude_pids=set(), log=self._log)
            mp = model_path()
            if not os.path.exists(mp):
                raise EngineError(f"model not found: {mp} (run tools/repack_model.py)")
            os.makedirs(LOG_DIR, exist_ok=True)
            self.log_path = os.path.join(LOG_DIR, f"server-{int(time.time())}.log")
            self.recent_log = []
            self.load_report = {}
            self.last_error = None
            args = [os.path.join(VENDOR_DIR, "llama-server.exe")] + self.cfg.to_args(mp)
            self._log("engine.start", {"args": args})
            creation = 0x08000000  # CREATE_NO_WINDOW
            f = open(self.log_path, "w", encoding="utf-8", errors="replace")
            self.proc = subprocess.Popen(args, cwd=VENDOR_DIR, stdout=f, stderr=subprocess.STDOUT,
                                         creationflags=creation, bufsize=1, text=True)
            _apply_proc_tuning(self.proc.pid, self.cfg, self._log)
            self.started_at = time.time()
            self.state = "loading"
            if self.telemetry is None:
                self.telemetry = hardware.Telemetry()
                self.telemetry.start()
            self.telemetry.proc_pid = self.proc.pid
            self._monitor = threading.Thread(target=self._watch, args=(self.proc, f), daemon=True,
                                             name="engine-watch")
            self._monitor.start()
            return {"ok": True, "pid": self.proc.pid, "log": self.log_path}

    def _watch(self, proc: subprocess.Popen, f) -> None:
        try:
            with open(self.log_path, "r", encoding="utf-8", errors="replace") as rf:
                while proc.poll() is None:
                    line = rf.readline()
                    if not line:
                        time.sleep(0.05)
                        continue
                    self._ingest(line.rstrip("\n"))
            rc = proc.poll()
            if rc not in (0, None):
                self.state = "error"
                self.last_error = f"llama-server exited with code {rc}"
                self._log("engine.exit", {"code": rc})
            else:
                self.state = "stopped"
        finally:
            try:
                f.close()
            except Exception:  # noqa: BLE001
                pass

    def _ingest(self, line: str) -> None:
        self.recent_log.append(line)
        if len(self.recent_log) > 400:
            del self.recent_log[:120]
        r = self.load_report
        if m := _RE_OFFLOAD.search(line):
            r["gpu_layers"] = int(m.group(1))
            r["total_layers"] = int(m.group(2))
        if m := _RE_OFFLOAD_CPU.search(line):
            r["cpu_layers"] = int(m.group(1))
        if m := _RE_BUF.search(line):
            r.setdefault("buffers", {})[m.group(1)] = float(m.group(2))
        if m := _RE_KV.search(line):
            r.setdefault("kv_mib", {})[m.group(1)] = float(m.group(2))
        if m := _RE_LOADTIME.search(line):
            r["load_time_ms"] = float(m.group(1))
        if m := _RE_QWEN.search(line):
            r["arch"] = m.group(1)
        if m := _RE_NCTX.search(line):
            r["n_ctx_train"] = int(m.group(1))
        if m := _RE_PARAMS.search(line):
            r["params"] = float(m.group(1)) * (1e9 if m.group(2) == "B" else 1e6)
        if m := _RE_SIZE.search(line):
            r["model_size_gib"] = float(m.group(1)) * (1024 ** 3 if m.group(2) == "B" else 1024 ** 2)
        low = line.lower()
        if any(h in low for h in _ERROR_HINTS) and "error" not in low[:4]:
            r.setdefault("warnings", [])
            if len(r["warnings"]) < 40:
                r["warnings"].append(line[:300])
        if ("listening on" in low or "server is listening" in low
                or "all slots are idle" in low or "model loaded" in low):
            if self.state != "ready":
                self.state = "ready"
                self._log("engine.ready", {"load": self.load_report})
                threading.Thread(target=self._warmup, daemon=True, name="engine-warmup").start()

    def _warmup(self) -> None:
        """Stage-2 synthetic warmup (runs right after the server is ready).

        1 tiny completion + 1 tiny chat (compiles Vulkan graphs/shaders),
        then one ~2k-token completion that touches many expert buckets and
        per-layer table rows via the real prefill path — this pre-faults the
        hot expert/page-cache working set so the first real user request
        does not pay the retrieval1 cold penalty.
        """
        def _post(path: str, payload: dict):
            body = json.dumps(payload).encode()
            req = urllib.request.Request(self._url(path), data=body,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=900) as r:
                r.read()

        try:
            _post("/completions", {"prompt": "warmup", "n_predict": 8, "temperature": 0.0,
                                   "top_k": 1, "stream": False})
            _post("/v1/chat/completions",
                  {"messages": [{"role": "user", "content": "hi"}],
                   "max_tokens": 8, "temperature": 0.0, "stream": False,
                   "chat_template_kwargs": {"enable_thinking": False}})
            # ~2k-token prefill: mixed prose/code vocabulary sweeps many
            # experts + per-layer embedding rows through the actual path.
            words = ("fabric cluster node latency throughput queue buffer cache storage engine "
                     "replication snapshot audit repair shard index vector tensor kernel memory "
                     "bandwidth scheduler thread worker signal window horizon mountain river "
                     "copper glass timber granite mercury cobalt amber violet cedar harbor "
                     "lantern compass anchor beacon orchard meadow cavern glacier tundra")
            chunk = ("Section: storage fabric audit. The operator observed queue depth, cache "
                     "misses and replication lag across every rack. " + words + ". ")
            prompt2k = (chunk * 22) + "\nSummarize the audit in one sentence."
            _post("/completions", {"prompt": prompt2k, "n_predict": 16, "temperature": 0.0,
                                   "top_k": 1, "stream": False})
            self._log("engine.warmup", {"ok": True, "stage2": True})
        except Exception as e:  # noqa: BLE001
            self._log("engine.warmup", {"ok": False, "error": str(e)[:200]})

    # ---------------------------------------------------------------- calls
    def _url(self, path: str) -> str:
        return f"http://{self.cfg.host}:{self.cfg.port}{path}"

    def health(self) -> dict:
        try:
            with urllib.request.urlopen(self._url("/health"), timeout=3) as r:
                return {"ok": r.status == 200, "body": json.loads(r.read() or b"{}")}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def wait_ready(self, timeout: float = 600, on_tick=None) -> bool:
        t0 = time.time()
        while time.time() - t0 < timeout:
            # state becomes "ready" only when *our* process logged that it is
            # listening, so an orphan server on the same port cannot fake readiness
            if self.state == "ready" and self.health().get("ok"):
                return True
            if self.proc and self.proc.poll() is not None:
                tail = "\n".join(self.recent_log[-25:])
                raise EngineError(f"server exited during load:\n{tail}")
            if on_tick:
                on_tick(time.time() - t0)
            time.sleep(0.5)
        raise EngineError("timed out waiting for llama-server readiness")

    def stop(self, timeout: float = 20) -> dict:
        with self._lock:
            p = self.proc
            if p and p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    p.kill()
            self.state = "stopped"
            self.proc = None
            if self.telemetry:
                self.telemetry.proc_pid = None
            return {"ok": True}

    def restart(self, cfg: ServerConfig | None = None) -> dict:
        self.stop()
        time.sleep(1.0)
        return self.start(cfg)
