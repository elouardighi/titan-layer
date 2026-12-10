"""
TITAN BRAIN - tensor residency, placement and cache management.

Facts this module relies on (all derived from the model file itself):
  * every tensor has a file offset and an exact byte size;
  * fused MoE expert tensors are 3-D [n_embd, n_ff, n_expert] and each expert
    occupies a contiguous byte range, so per-expert reads are physically
    possible even though stock ggml allocates the fused tensor as one buffer;
  * llama.cpp decides residency per tensor: Vulkan buffers for offloaded
    layers, host buffers (file-backed when mmap is on) for the rest.

TITAN BRAIN therefore models residency from the *actual* launch configuration,
persists access bookkeeping in SQLite, and reports measured I/O rather than
inventing per-tensor throughput.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from dataclasses import dataclass, field, asdict
from typing import Any

from . import engine as engine_mod
from .gguf import read_gguf
from .lemonslice import tensor_role

TIERS = ("vram", "ram", "nvme")

_SPLIT_RE = re.compile(r"^(.*)-(\d{5})-of-(\d{5})\.gguf$", re.IGNORECASE)


def split_shards(path: str) -> list[str]:
    """Return every shard of a split GGUF, in order.

    llama.cpp requires all shards next to each other; the inventory must read
    all of them or the residency accounting silently omits the largest tensors
    (Qwen4 stores its Engram/table payload in a separate shard).
    """
    d = os.path.dirname(path)
    m = _SPLIT_RE.match(os.path.basename(path))
    if not m:
        return [path]
    prefix, _cur, total = m.group(1), int(m.group(2)), int(m.group(3))
    out = []
    for i in range(1, total + 1):
        cand = os.path.join(d, f"{prefix}-{i:05d}-of-{total:05d}.gguf")
        if os.path.isfile(cand):
            out.append(cand)
    return out or [path]


def _pread(fd: int, size: int, offset: int) -> bytes:
    """Windows has no os.pread; seek+read is equivalent for a single reader."""
    os.lseek(fd, offset, os.SEEK_SET)
    out = bytearray()
    while len(out) < size:
        b = os.read(fd, size - len(out))
        if not b:
            break
        out.extend(b)
    return bytes(out)


@dataclass
class TensorRecord:
    name: str
    layer: int
    role: str
    ggml_type: str
    dims: list[int]
    bytes: int
    offset: int = 0
    file: str = ""
    tier: str = "nvme"
    experts: int = 0
    expert_stride: int = 0
    access_count: int = 0
    last_access: float = 0.0
    transfer_bytes: int = 0

    @property
    def label(self) -> str:
        return f"blk.{self.layer}.{self.role}"


class BrainDB:
    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.lock = threading.Lock()
        self.con = sqlite3.connect(path, check_same_thread=False)
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.executescript("""
        CREATE TABLE IF NOT EXISTS tensors (
            name TEXT PRIMARY KEY, layer INTEGER, role TEXT, ggml_type TEXT,
            dims TEXT, bytes INTEGER, offset INTEGER, file TEXT, tier TEXT,
            experts INTEGER, expert_stride INTEGER, access_count INTEGER DEFAULT 0,
            last_access REAL DEFAULT 0, transfer_bytes INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS idx_tensor_layer ON tensors(layer);
        CREATE TABLE IF NOT EXISTS placements (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, config_id TEXT,
            json TEXT);
        """)
        self.con.commit()

    def upsert_many(self, records: list[TensorRecord]) -> None:
        with self.lock:
            self.con.executemany(
                """INSERT INTO tensors(name,layer,role,ggml_type,dims,bytes,offset,file,tier,
                       experts,expert_stride,access_count,last_access,transfer_bytes)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(name) DO UPDATE SET
                       layer=excluded.layer, role=excluded.role, ggml_type=excluded.ggml_type,
                       dims=excluded.dims, bytes=excluded.bytes, offset=excluded.offset,
                       file=excluded.file, tier=excluded.tier, experts=excluded.experts,
                       expert_stride=excluded.expert_stride""",
                [(r.name, r.layer, r.role, r.ggml_type, json.dumps(r.dims), r.bytes, r.offset,
                  r.file, r.tier, r.experts, r.expert_stride, r.access_count, r.last_access,
                  r.transfer_bytes) for r in records])
            self.con.commit()

    def bump_access(self, names: list[str], n: int) -> None:
        if not names:
            return
        with self.lock:
            now = time.time()
            self.con.executemany(
                "UPDATE tensors SET access_count=access_count+?, last_access=? WHERE name=?",
                [(n, now, nm) for nm in names])
            self.con.commit()

    def placement_count(self) -> int:
        return int(self.con.execute("SELECT COUNT(*) FROM placements").fetchone()[0])


class Brain:
    def __init__(self, log=None):
        self.log = log or (lambda *a, **k: None)
        self.tensors: list[TensorRecord] = []
        self.by_name: dict[str, TensorRecord] = {}
        self.layers: dict[int, dict] = {}
        self.meta: dict = {}
        self.db = BrainDB(os.path.join(engine_mod.DATA_DIR, "titan.db"))
        self.lock = threading.RLock()
        self.warm_thread: threading.Thread | None = None
        self.warm_state: dict = {"active": False, "progress": 0.0, "bytes": 0, "target": 0,
                                 "reading": None, "seconds": 0.0, "rate_mbps": 0.0}
        self.expert_probe: dict = {}
        self.engine: engine_mod.Engine | None = None
        self.layer_state: dict[int, str] = {}
        self.warmed_layers: set[int] = set()
        self._last_tokens = 0
        self._last_ts = time.time()
        self.io_history: list[dict] = []
        self.loaded = False

    # ------------------------------------------------------------- inventory
    def load(self, gguf_path: str | None = None) -> dict:
        path = gguf_path or engine_mod.model_path()
        if not os.path.exists(path):
            raise FileNotFoundError(path)
        shards = split_shards(path)
        tensors: list[TensorRecord] = []
        first = None
        seen: set[str] = set()
        for shard in shards:
            g = read_gguf(shard)
            if first is None:
                first = g
            for t in g.tensors:
                if t.name in seen:
                    continue
                seen.add(t.name)
                layer = -1
                if t.name.startswith("blk."):
                    try:
                        layer = int(t.name.split(".")[1])
                    except (IndexError, ValueError):
                        layer = -1
                role = tensor_role(t.name)
                n_exp = 0
                stride = 0
                if role == "expert" and len(t.dims) >= 3:
                    n_exp = int(t.dims[-1])
                    stride = t.nbytes // n_exp
                tensors.append(TensorRecord(name=t.name, layer=layer, role=role,
                                            ggml_type=t.type_name, dims=list(t.dims),
                                            bytes=t.nbytes, offset=t.abs_offset,
                                            file=os.path.basename(shard),
                                            experts=n_exp, expert_stride=stride))
        self.db.upsert_many(tensors)
        with self.lock:
            self.tensors = tensors
            self.by_name = {t.name: t for t in tensors}
            arch = first.get("general.architecture")
            self.meta = {
                "path": path,
                "shards": [os.path.basename(s) for s in shards],
                "bytes": sum(t.bytes for t in tensors),
                "tensor_count": len(tensors),
                "architecture": arch,
                "block_count": first.get(f"{arch}.block_count", 40),
                "alignment": first.alignment,
            }
            self._rebuild_layers()
            self.loaded = True
        return self.meta

    def _rebuild_layers(self) -> None:
        layers: dict[int, dict] = {}
        for t in self.tensors:
            if t.layer < 0:
                continue
            L = layers.setdefault(t.layer, {"layer": t.layer, "bytes": 0, "tensor_count": 0,
                                            "expert_bytes": 0, "dense_bytes": 0,
                                            "experts": 0, "ssm": False, "vram": 0,
                                            "ram": 0, "nvme": 0, "executions": 0,
                                            "tensors": []})
            L["bytes"] += t.bytes
            L["tensor_count"] += 1
            if t.role == "expert":
                L["expert_bytes"] += t.bytes
                if t.experts:
                    L["experts"] = t.experts
            else:
                L["dense_bytes"] += t.bytes
            if t.role == "ssm":
                L["ssm"] = True
            L["tensors"].append(t.name)
        for idx, L in layers.items():
            L["kind"] = "ssm" if L["ssm"] else "attention"
        self.layers = layers

    # ------------------------------------------------------------- placement
    def apply_placement(self, cfg: engine_mod.ServerConfig) -> dict:
        """Reproduce llama.cpp's per-tensor device decision for this config."""
        with self.lock:
            n_total = max((L for L in self.layers), default=40) + 1
            ngl = cfg.n_gpu_layers
            gpu_all = ngl >= 999 or ngl > n_total
            ncmoe = n_total if getattr(cfg, "cpu_moe_all", False) else cfg.n_cpu_moe
            totals = {"vram": 0, "ram": 0, "nvme": 0}
            per_layer = {}
            per_layer_nvme = {}
            for t in self.tensors:
                if t.role == "engram":
                    # Engram / n-gram tables are sparse and enormous: disk only.
                    on_gpu = False
                    tier = "nvme"
                elif t.role == "mtp":
                    # Built-in MTP head is tiny and latency-critical: pin to L1.
                    on_gpu = True
                    tier = "vram"
                else:
                    if t.layer < 0:  # shared tensors
                        on_gpu = gpu_all or ngl > n_total
                    else:
                        layer_on_gpu = gpu_all or t.layer < ngl
                        if t.role == "expert" and t.layer < ncmoe:
                            layer_on_gpu = False
                        on_gpu = layer_on_gpu
                    tier = "vram" if on_gpu else "ram"
                t.tier = tier
                totals[tier] += t.bytes
                if t.layer >= 0:
                    per_layer.setdefault(t.layer, 0)
                    per_layer[t.layer] += t.bytes if on_gpu else 0
                    if tier == "nvme":
                        per_layer_nvme[t.layer] = per_layer_nvme.get(t.layer, 0) + t.bytes
            for idx, L in self.layers.items():
                v = per_layer.get(idx, 0)
                nv = per_layer_nvme.get(idx, 0)
                L["vram"] = v
                L["nvme"] = nv
                L["ram"] = max(0, L["bytes"] - v - nv)
                if L["bytes"] and L["ram"] == 0 and v > 0:
                    self.layer_state[idx] = "GPU_READY"
                elif L["ram"] == 0 and nv > 0:
                    self.layer_state[idx] = "L3_ONLY"
                else:
                    self.layer_state[idx] = ("CACHED" if idx in self.warmed_layers else "RAM_READY")
            self.db.upsert_many(self.tensors)
            self.placement = {"totals": totals, "n_gpu_layers": ngl, "n_cpu_moe": ncmoe,
                              "gpu_all": gpu_all}
            return self.placement

    # ------------------------------------------------------------- state API
    def state(self, telemetry: dict | None = None) -> dict:
        with self.lock:
            if not self.loaded:
                return {"loaded": False}
            totals = {"vram": 0, "ram": 0, "nvme": 0}
            for t in self.tensors:
                totals[t.tier] = totals.get(t.tier, 0) + t.bytes
            expert_bytes = sum(t.bytes for t in self.tensors if t.role == "expert")
            expert_vram = sum(t.bytes for t in self.tensors if t.role == "expert" and t.tier == "vram")
            n_expert = next((t.experts for t in self.tensors if t.role == "expert" and t.experts), 0)
            layers = []
            for idx in sorted(self.layers):
                L = self.layers[idx]
                layers.append({
                    "layer": idx,
                    "kind": L["kind"],
                    "bytes": L["bytes"],
                    "expert_bytes": L["expert_bytes"],
                    "dense_bytes": L["dense_bytes"],
                    "vram_bytes": L["vram"],
                    "ram_bytes": L["ram"],
                    "nvme_bytes": 0,
                    "experts": L["experts"],
                    "tensor_count": L["tensor_count"],
                    "executions": L["executions"],
                    "state": self.layer_state.get(idx, "CACHED" if L["ram"] == 0 else "RAM_READY"),
                    "tensors": L["tensors"],
                })
            shared = [t for t in self.tensors if t.layer < 0]
            return {
                "loaded": True,
                "meta": self.meta,
                "totals": totals,
                "expert": {
                    "bytes": expert_bytes, "vram_bytes": expert_vram,
                    "count_per_layer": n_expert,
                    "note": ("Fused 3-D expert tensors: an expert is a contiguous byte range, "
                             "but ggml allocates the whole tensor, so residency is per tensor."),
                },
                "layers": layers,
                "shared": [{"name": t.name, "bytes": t.bytes, "tier": t.tier, "type": t.ggml_type}
                           for t in shared],
                "placement": getattr(self, "placement", {}),
                "warm": dict(self.warm_state),
                "expert_probe": self.expert_probe,
                "telemetry": telemetry or {},
            }

    def layer_detail(self, idx: int) -> dict:
        L = self.layers.get(idx)
        if not L:
            return {"error": "unknown layer"}
        return {
            "layer": idx, "kind": L["kind"], "bytes": L["bytes"], "state": "RAM_READY",
            "tensors": [{**asdict(self.by_name[n]), "dims": self.by_name[n].dims}
                        for n in L["tensors"]],
        }

    def record_tokens(self, n_tokens: int) -> None:
        """Every generated/ingested token executes every block exactly once."""
        with self.lock:
            for idx in self.layers:
                self.layers[idx]["executions"] += n_tokens
            self._last_tokens += n_tokens
        names = [t.name for t in self.tensors if t.role in ("ssm", "attention", "expert")]
        # access stats are written at layer granularity, throttled by the caller
        self._pending_access = (names, n_tokens)

    # ------------------------------------------------------------- page cache
    def warm(self, fraction: float = 1.0, chunk: int = 8 << 20) -> dict:
        """Read CPU-resident tensors from NVMe into the OS page cache.

        This is an explicit, cancellable read-ahead: it turns cold mmap page
        faults into sequential I/O during load instead of random faults during
        generation.
        """
        if self.warm_thread and self.warm_thread.is_alive():
            return {"ok": False, "error": "warm already running"}
        # Never warm Engram/L3 tensors: the whole point is to keep them off RAM.
        targets = [t for t in self.tensors if t.tier == "ram" and t.role != "engram"]
        targets.sort(key=lambda t: (t.layer, t.offset))
        if fraction < 1.0:
            keep = max(1, int(len(targets) * fraction))
            targets = targets[:keep]
        total = sum(t.bytes for t in targets)
        self.warm_state = {"active": True, "progress": 0.0, "bytes": 0, "target": total,
                           "reading": None, "seconds": 0.0, "rate_mbps": 0.0, "error": None}
        base_dir = os.path.dirname(self.meta.get("path", ""))

        def run():
            t0 = time.time()
            done = 0
            fds: dict[str, int] = {}
            try:
                try:
                    for t in targets:
                        self.warm_state["reading"] = t.name
                        if t.layer >= 0:
                            self.layer_state[t.layer] = "READING"
                        fp = os.path.join(base_dir, t.file) if t.file else self.meta.get("path")
                        fd = fds.get(fp)
                        if fd is None:
                            fd = os.open(fp, os.O_RDONLY | getattr(os, "O_BINARY", 0))
                            fds[fp] = fd
                        off = t.offset
                        left = t.bytes
                        while left > 0:
                            n = min(chunk, left)
                            _pread(fd, n, off)
                            off += n
                            left -= n
                            done += n
                            self.warm_state["bytes"] = done
                            self.warm_state["progress"] = done / total if total else 1.0
                            if not self.warm_state["active"]:
                                raise InterruptedError("cancelled")
                    for layer in sorted({t.layer for t in targets if t.layer >= 0}):
                        self.layer_state[layer] = "CACHED"
                        self.warmed_layers.add(layer)
                finally:
                    for fd in fds.values():
                        os.close(fd)
            except InterruptedError:
                self.warm_state["error"] = "cancelled"
            except Exception as e:  # noqa: BLE001
                self.warm_state["error"] = str(e)
            finally:
                dt = max(time.time() - t0, 1e-6)
                self.warm_state.update({"active": False, "reading": None, "seconds": round(dt, 2),
                                        "rate_mbps": round(done / 1e6 / dt, 2)})

        self.warm_thread = threading.Thread(target=run, daemon=True, name="titan-warm")
        self.warm_thread.start()
        return {"ok": True, "bytes": total, "tensors": len(targets)}

    def cancel_warm(self) -> dict:
        self.warm_state["active"] = False
        return {"ok": True}

    # ------------------------------------------------------------- expert probe
    def probe_expert_reads(self, layers: int = 3, experts: int = 8, repeats: int = 3) -> dict:
        """
        Measure real random per-expert read latency/cost from NVMe.

        This is the empirical test behind the design decision: can the engine
        fetch only the routed experts of a layer from disk?
        """
        path = self.meta.get("path")
        if not path:
            return {"ok": False, "error": "model not loaded"}
        targets = [t for t in self.tensors if t.role == "expert"][:layers * 3]
        results = []
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))
        try:
            for t in targets:
                lat = []
                for r in range(repeats):
                    t0 = time.perf_counter()
                    for e in range(experts):
                        off = t.offset + e * t.expert_stride
                        _pread(fd, t.expert_stride, off)
                    lat.append((time.perf_counter() - t0) * 1e3)
                results.append({"tensor": t.name, "expert_bytes": t.expert_stride,
                                "expert_reads": experts, "latency_ms": lat,
                                "median_ms": sorted(lat)[len(lat) // 2]})
        finally:
            os.close(fd)
        med = sorted(r["median_ms"] for r in results)[len(results) // 2] if results else 0
        per_layer = med * 3  # three fused expert tensors per block
        self.expert_probe = {
            "ok": True, "samples": results, "median_layer_ms": round(med, 3),
            "estimated_ms_per_token_if_experts_streamed": round(per_layer * len(self.layers), 1),
            "measured_at": time.time(),
        }
        return self.expert_probe


def load_config_for_engine(cfg: engine_mod.ServerConfig) -> dict:
    return cfg.to_dict()
