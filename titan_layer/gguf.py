"""
Minimal, strict GGUF v3 reader/writer used by TITAN LAYER.

It is deliberately faithful to the format: metadata values are kept as raw
bytes so that a repack cannot alter the tokenizer, chat template, sampling
defaults or any hyper-parameter.  Tensor data is copied byte for byte, so a
reconstructed monolithic GGUF is numerically identical to the quantised
source.
"""
from __future__ import annotations

import hashlib
import mmap
import os
import struct
from dataclasses import dataclass, field
from typing import BinaryIO

MAGIC = b"GGUF"

# ggml_type -> (name, block_size, type_size_bytes)
GGML_TYPES: dict[int, tuple[str, int, int]] = {
    0: ("F32", 1, 4),
    1: ("F16", 1, 2),
    2: ("Q4_0", 32, 18),
    3: ("Q4_1", 32, 20),
    6: ("Q5_0", 32, 22),
    7: ("Q5_1", 32, 24),
    8: ("Q8_0", 32, 34),
    9: ("Q8_1", 32, 36),
    10: ("Q2_K", 256, 84),
    11: ("Q3_K", 256, 110),
    12: ("Q4_K", 256, 144),
    13: ("Q5_K", 256, 176),
    14: ("Q6_K", 256, 210),
    15: ("Q8_K", 256, 292),
    16: ("IQ2_XXS", 256, 66),
    17: ("IQ2_XS", 256, 74),
    18: ("IQ3_XXS", 256, 98),
    19: ("IQ1_S", 256, 50),
    20: ("IQ4_NL", 32, 18),
    21: ("IQ3_S", 256, 110),
    22: ("IQ2_S", 256, 82),
    23: ("IQ4_XS", 256, 136),
    24: ("I8", 1, 1),
    25: ("I16", 1, 2),
    26: ("I32", 1, 4),
    27: ("I64", 1, 8),
    28: ("F64", 1, 8),
    29: ("IQ1_M", 256, 56),
    30: ("BF16", 1, 2),
    34: ("TQ1_0", 256, 54),
    35: ("TQ2_0", 256, 66),
    39: ("MXFP4", 32, 17),
    40: ("NVFP4", 32, 17),
    41: ("Q1_0", 128, 18),
    42: ("Q2_0", 128, 18),
    43: ("F8_E4M3", 1, 1),
}

# gguf metadata value types
T_U8, T_I8, T_U16, T_I16, T_U32, T_I32, T_F32, T_BOOL, T_STR, T_ARR, T_U64, T_I64, T_F64 = range(13)

_SCALAR = {T_U8: "<B", T_I8: "<b", T_U16: "<H", T_I16: "<h", T_U32: "<I",
           T_I32: "<i", T_F32: "<f", T_U64: "<Q", T_I64: "<q", T_F64: "<d", T_BOOL: "<?", T_STR: None}


class GGUFError(RuntimeError):
    pass


@dataclass
class TensorInfo:
    name: str
    dims: tuple[int, ...]
    ggml_type: int
    offset: int          # relative to the data section of its source file
    file: str = ""       # source file (lemonslice) / model file
    file_data_start: int = 0

    @property
    def type_name(self) -> str:
        return GGML_TYPES.get(self.ggml_type, (f"UNKNOWN_{self.ggml_type}", 1, 1))[0]

    @property
    def n_elements(self) -> int:
        n = 1
        for d in self.dims:
            n *= d
        return n

    @property
    def nbytes(self) -> int:
        name, blck, tsize = GGML_TYPES.get(self.ggml_type, (f"UNKNOWN_{self.ggml_type}", 1, 1))
        n = self.n_elements
        if n % blck:
            raise GGUFError(f"{self.name}: element count {n} not divisible by block {blck}")
        return n // blck * tsize

    @property
    def abs_offset(self) -> int:
        return self.file_data_start + self.offset


@dataclass
class GGUFFile:
    path: str
    version: int
    tensors: list[TensorInfo]
    tensor_count_declared: int
    kv_count: int
    meta_raw: dict[str, bytes]          # key -> raw (key_len,key,type,value) bytes
    meta: dict[str, object]            # decoded values (arrays/scalars)
    data_start: int
    alignment: int
    file_size: int
    header_end: int = 0

    def get(self, key: str, default=None):
        return self.meta.get(key, default)

    def tensor(self, name: str) -> TensorInfo | None:
        for t in self.tensors:
            if t.name == name:
                return t
        return None

    @property
    def data_bytes(self) -> int:
        if not self.tensors:
            return 0
        return max(t.offset + t.nbytes for t in self.tensors)


class _Reader:
    __slots__ = ("buf", "pos", "path")

    def __init__(self, buf, path: str):
        self.buf = buf
        self.pos = 0
        self.path = path

    def take(self, n: int) -> bytes:
        b = self.buf[self.pos:self.pos + n]
        if len(b) != n:
            raise GGUFError(f"{self.path}: truncated at {self.pos} (+{n})")
        self.pos += n
        return b

    def u32(self) -> int:
        return struct.unpack("<I", self.take(4))[0]

    def u64(self) -> int:
        return struct.unpack("<Q", self.take(8))[0]

    def string(self) -> str:
        n = self.u64()
        return self.take(n).decode("utf-8", "replace")


def _read_value(r: _Reader):
    vt = r.u32()
    start = r.pos - 4
    val = _decode_value(r, vt)
    return vt, val, start, r.pos


def _decode_value(r: _Reader, vt: int):
    if vt in _SCALAR and vt != T_STR:
        fmt = _SCALAR[vt]
        n = struct.calcsize(fmt)
        return struct.unpack(fmt, r.take(n))[0]
    if vt == T_STR:
        return r.string()
    if vt == T_ARR:
        et = r.u32()
        n = r.u64()
        out = []
        for _ in range(n):
            out.append(_decode_value(r, et))
        return out
    raise GGUFError(f"unknown metadata value type {vt} in {r.path}")


def read_gguf(path: str, with_meta_raw: bool = True) -> GGUFFile:
    size = os.path.getsize(path)
    version = 0
    for budget in (64 << 20, 512 << 20):
        with open(path, "rb") as f:
            head = f.read(24)
            if head[:4] != MAGIC:
                raise GGUFError(f"{path}: bad magic {head[:4]!r}")
            version, = struct.unpack("<I", head[4:8])
            meta_len = min(budget, size)
            f.seek(0)
            buf = f.read(meta_len)
        if version != 3:
            raise GGUFError(f"{path}: unsupported GGUF version {version}")
        try:
            return _parse_gguf(path, size, buf)
        except GGUFError:
            if meta_len >= size or budget >= (512 << 20):
                raise
    raise GGUFError(f"{path}: could not parse header")


def _parse_gguf(path: str, size: int, buf: bytes) -> GGUFFile:
    r = _Reader(buf, path)
    r.pos = 8
    n_tensors = r.u64()
    n_kv = r.u64()
    meta_raw: dict[str, bytes] = {}
    meta: dict[str, object] = {}
    for _ in range(n_kv):
        kstart = r.pos
        key = r.string()
        vt, val, _, _ = _read_value(r)
        meta_raw[key] = buf[kstart:r.pos]
        meta[key] = val

    alignment = int(meta.get("general.alignment", 32) or 32)
    tensors: list[TensorInfo] = []
    for _ in range(n_tensors):
        name = r.string()
        n_dims = r.u32()
        dims = tuple(struct.unpack("<Q", r.take(8))[0] for _ in range(n_dims))
        gtype = r.u32()
        off = r.u64()
        tensors.append(TensorInfo(name=name, dims=dims, ggml_type=gtype, offset=off, file=path))

    info_end = r.pos
    data_start = (info_end + alignment - 1) // alignment * alignment
    for t in tensors:
        t.file_data_start = data_start

    return GGUFFile(path=path, version=3, tensors=tensors, tensor_count_declared=n_tensors,
                    kv_count=n_kv, meta_raw=meta_raw, meta=meta, data_start=data_start,
                    alignment=alignment, file_size=size, header_end=info_end)


def sha256_region(path: str, offset: int, length: int, chunk: int = 8 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        f.seek(offset)
        left = length
        while left:
            b = f.read(min(chunk, left))
            if not b:
                break
            h.update(b)
            left -= len(b)
    return h.hexdigest()


def write_gguf(out_path: str,
               meta_raw_list: list[bytes],
               tensors: list[TensorInfo],
               sources: dict[str, str],
               alignment: int = 32,
               progress=None) -> dict:
    """
    Write a monolithic GGUF.

    meta_raw_list: ordered raw KV byte blobs (copied verbatim)
    tensors:       final tensor list; `offset` is ignored and recomputed
    sources:       tensor source path -> file path
    """
    # compute data offsets
    data_offsets: list[int] = []
    cur = 0
    for t in tensors:
        cur = (cur + alignment - 1) // alignment * alignment
        data_offsets.append(cur)
        cur += t.nbytes
    data_size = cur

    # encode tensor info section
    infos = bytearray()
    for t, off in zip(tensors, data_offsets):
        nb = t.name.encode()
        infos += struct.pack("<Q", len(nb)) + nb
        infos += struct.pack("<I", len(t.dims))
        for d in t.dims:
            infos += struct.pack("<Q", d)
        infos += struct.pack("<I", t.ggml_type)
        infos += struct.pack("<Q", off)

    kv_blob = b"".join(meta_raw_list)
    header = bytearray()
    header += MAGIC + struct.pack("<IQQ", 3, len(tensors), len(meta_raw_list))
    header += kv_blob
    header += infos
    pad = (alignment - len(header) % alignment) % alignment
    header += b"\x00" * pad

    tmp = out_path + ".tmp"
    written = 0
    with open(tmp, "wb", buffering=1 << 22) as out:
        out.write(header)
        # tensors are laid out in `tensors` order (shared first, then blocks)
        order = list(range(len(tensors)))
        for idx in order:
            t = tensors[idx]
            want = data_offsets[idx]
            if out.tell() != len(header) + want:
                # alignment gap
                gap = len(header) + want - out.tell()
                if gap < 0:
                    raise GGUFError("internal: overlapping tensor data")
                out.write(b"\x00" * gap)
            src = sources[t.name]
            with open(src, "rb") as f:
                f.seek(t.abs_offset)
                left = t.nbytes
                while left:
                    b = f.read(min(1 << 23, left))
                    if not b:
                        raise GGUFError(f"{src}: unexpected EOF in {t.name}")
                    out.write(b)
                    left -= len(b)
            written += t.nbytes
            if progress:
                progress(written, data_size, t.name)
    os.replace(tmp, out_path)
    return {"path": out_path, "tensors": len(tensors), "data_size": data_size,
            "header_size": len(header), "file_size": len(header) + data_size}
