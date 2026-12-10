"""
LemonSlice (lemonslice-gguf-v1) loader: inspection, integrity validation and
loss-free reconstruction of the original monolithic GGUF.

The format stores every transformer block as a standalone GGUF with its own
complete metadata block, plus one shared.gguf holding the embedding, final
norm and output projection.  Tensor payloads are the original Q4_K_M bytes.

TITAN LAYER never re-quantises and never drops tensors: `repack()` copies
every tensor payload verbatim into a single GGUF that stock ggml/llama.cpp
runtimes can load.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from typing import Iterable

from .gguf import GGUFFile, GGUFError, TensorInfo, read_gguf, write_gguf

LAYER_FILE_RE = re.compile(r"^layer_(\d{4})\.gguf$")

# Tensors that must exist on every attention block (Qwen3.5 hybrid full-attention)
ATTN_REQUIRED = [
    "attn_q.weight", "attn_k.weight", "attn_v.weight", "attn_output.weight",
    "attn_q_norm.weight", "attn_k_norm.weight",
]
# Tensors that must exist on every SSM/GDN block
SSM_REQUIRED = [
    "attn_qkv.weight", "attn_gate.weight", "ssm_a", "ssm_alpha.weight",
    "ssm_beta.weight", "ssm_conv1d.weight", "ssm_dt.bias", "ssm_norm.weight",
    "ssm_out.weight",
]
MOE_REQUIRED = [
    "ffn_gate_inp.weight", "ffn_gate_inp_shexp.weight",
    "ffn_gate_exps.weight", "ffn_down_exps.weight", "ffn_up_exps.weight",
    "ffn_gate_shexp.weight", "ffn_down_shexp.weight", "ffn_up_shexp.weight",
]


class ValidationError(RuntimeError):
    pass


@dataclass
class LayerFile:
    index: int
    path: str
    gguf: GGUFFile
    kind: str                    # "ssm" | "attention"
    size_bytes: int
    tensors: list[TensorInfo]
    expert_tensors: list[str] = field(default_factory=list)
    expert_count: int = 0
    expert_dim: int = 0
    expert_stride: int = 0


@dataclass
class ModelInventory:
    root: str
    manifest: dict
    shared: GGUFFile
    layers: list[LayerFile]
    tensors: list[TensorInfo]
    architecture: str
    hparams: dict
    total_bytes: int
    warnings: list[str] = field(default_factory=list)

    def summary(self) -> dict:
        kinds = {l.index: l.kind for l in self.layers}
        return {
            "root": self.root,
            "architecture": self.architecture,
            "block_count": len(self.layers),
            "total_tensors": len(self.tensors),
            "total_weight_bytes": self.total_bytes,
            "ssm_layers": [i for i, k in kinds.items() if k == "ssm"],
            "attention_layers": [i for i, k in kinds.items() if k == "attention"],
            "hparams": self.hparams,
            "experts": {
                "count": self.layers[0].expert_count,
                "per_layer": True,
                "tensor_example": self.layers[0].expert_tensors[:3],
            },
        }


def _num(d: dict, key: str, default=None):
    v = d.get(key, default)
    try:
        return int(v) if isinstance(v, (int, float)) else v
    except Exception:  # noqa: BLE001
        return v


def load_inventory(root: str, deep_validate: bool = True) -> ModelInventory:
    mpath = os.path.join(root, "manifest.json")
    if not os.path.exists(mpath):
        raise ValidationError(f"manifest.json not found in {root}")
    with open(mpath, "r", encoding="utf-8") as f:
        manifest = json.load(f)
    if manifest.get("format") != "lemonslice-gguf-v1":
        raise ValidationError(f"unsupported format: {manifest.get('format')!r}")

    shared_path = os.path.join(root, manifest["shared_file"]["file"])
    shared = read_gguf(shared_path)
    arch = shared.get("general.architecture")
    if arch != manifest.get("architecture"):
        raise ValidationError(f"architecture mismatch: metadata={arch} manifest={manifest.get('architecture')}")

    # hparams exposed by gguf
    hp = {}
    for k, v in shared.meta.items():
        if k.startswith(f"{arch}."):
            hp[k.split(".", 1)[1]] = v
    if int(shared.get(f"{arch}.block_count", -1)) != int(manifest["block_count"]):
        raise ValidationError("block_count mismatch between metadata and manifest")

    layers: list[LayerFile] = []
    seen: set[int] = set()
    all_tensors: list[TensorInfo] = list(shared.tensors)
    warnings: list[str] = []

    for entry in manifest["layers"]:
        idx = int(entry["layer_index"])
        path = os.path.join(root, entry["file"])
        if not os.path.exists(path):
            raise ValidationError(f"missing layer file {entry['file']}")
        g = read_gguf(path)
        names = [t.name for t in g.tensors]
        if names != entry["tensors"]:
            raise ValidationError(f"{entry['file']}: tensor list differs from manifest")
        if len(g.tensors) != entry["tensor_count"]:
            raise ValidationError(f"{entry['file']}: tensor count {len(g.tensors)} != {entry['tensor_count']}")
        if g.file_size != entry["size_bytes"]:
            raise ValidationError(f"{entry['file']}: size {g.file_size} != {entry['size_bytes']}")

        has_ssm = any(n.startswith(f"blk.{idx}.ssm_") for n in names)
        has_attn = any(n.startswith(f"blk.{idx}.attn_q.") for n in names)
        if has_ssm == has_attn:
            raise ValidationError(f"{entry['file']}: cannot classify block as SSM or attention")
        kind = "ssm" if has_ssm else "attention"
        required = (SSM_REQUIRED if kind == "ssm" else ATTN_REQUIRED) + MOE_REQUIRED
        missing = [r for r in required if f"blk.{idx}.{r}" not in names]
        if missing:
            raise ValidationError(f"{entry['file']}: missing tensors {missing}")

        exps = [t for t in g.tensors if t.name.endswith("_exps.weight")]
        if not exps:
            raise ValidationError(f"{entry['file']}: no expert tensors")
        counts = {t.dims[-1] for t in exps}
        if len(counts) != 1:
            raise ValidationError(f"{entry['file']}: inconsistent expert counts {counts}")
        n_expert = exps[0].dims[-1]
        if int(shared.get(f"{arch}.expert_count", n_expert)) != n_expert:
            raise ValidationError(f"{entry['file']}: expert count {n_expert} != metadata")
        # per-expert stride (bytes) of the fused 3-D expert tensor
        ex0 = exps[0]
        gate = next((t for t in exps if t.name.endswith("ffn_gate_exps.weight")), ex0)
        down = next((t for t in exps if t.name.endswith("ffn_down_exps.weight")), ex0)
        per_expert_elems = ex0.n_elements // n_expert
        stride = ex0.nbytes // n_expert
        n_ff_exp = int(gate.dims[1] if gate is not ex0 or gate.name.endswith("gate_exps.weight") else down.dims[0])

        if deep_validate:
            expected = g.data_start + max(t.offset + t.nbytes for t in g.tensors)
            if expected > g.file_size:
                raise ValidationError(f"{entry['file']}: data extends past EOF ({expected} > {g.file_size})")
            trailing = g.file_size - expected
            if trailing >= 4096:
                # A few published files carry unreferenced trailing bytes.  They are
                # not part of any tensor, are never read by the runtime and are not
                # copied into the reconstruction; record them instead of failing.
                if trailing > (64 << 20):
                    raise ValidationError(f"{entry['file']}: {trailing} unreferenced bytes is implausible")
                warnings.append(f"{entry['file']}: {trailing} unreferenced trailing bytes "
                                f"({trailing/1e6:.2f} MB, ignored)")

        layers.append(LayerFile(index=idx, path=path, gguf=g, kind=kind, size_bytes=g.file_size,
                                tensors=list(g.tensors), expert_tensors=[t.name for t in exps],
                                expert_count=int(n_expert), expert_dim=int(n_ff_exp),
                                expert_stride=int(stride)))
        if idx in seen:
            raise ValidationError(f"duplicate layer index {idx}")
        seen.add(idx)
        all_tensors.extend(g.tensors)

    if sorted(seen) != list(range(int(manifest["block_count"]))):
        raise ValidationError("layer indices are not contiguous 0..block_count-1")
    layers.sort(key=lambda l: l.index)
    if len(all_tensors) != int(manifest["total_tensors"]):
        raise ValidationError(f"total tensors {len(all_tensors)} != manifest {manifest['total_tensors']}")

    # tensor names must be unique
    names = [t.name for t in all_tensors]
    if len(set(names)) != len(names):
        dupes = {n for n in names if names.count(n) > 1}
        raise ValidationError(f"duplicate tensor names: {sorted(dupes)[:5]}")

    # every block index must appear
    for i in range(int(manifest["block_count"])):
        if not any(n.startswith(f"blk.{i}.") for n in names):
            raise ValidationError(f"no tensors for block {i}")

    total = sum(t.nbytes for t in all_tensors)
    inv = ModelInventory(root=root, manifest=manifest, shared=shared, layers=layers,
                         tensors=all_tensors, architecture=str(arch), hparams=hp, total_bytes=total,
                         warnings=warnings)
    _check_hybrid_pattern(inv)
    return inv


def _check_hybrid_pattern(inv: ModelInventory) -> None:
    meta_layers = inv.shared.get(f"{inv.architecture}.full_attention_interval")
    attn = [l.index for l in inv.layers if l.kind == "attention"]
    if meta_layers:
        interval = int(meta_layers)
        expected = [i for i in range(len(inv.layers)) if (i + 1) % interval == 0]
        if attn != expected:
            raise ValidationError(f"attention layer pattern {attn} != expected every {interval} layers")
    # Qwen3.5 hybrid: 30 SSM + 10 attention for 40 blocks
    if len(attn) != 10:
        raise ValidationError(f"expected 10 full-attention blocks, found {len(attn)}")


def repack(inv: ModelInventory, out_path: str, progress=None) -> dict:
    """Reconstruct a standard monolithic GGUF, byte-identical payloads."""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    # metadata order = shared.gguf order (dict preserves insertion order)
    meta_raw = [inv.shared.meta_raw[k] for k in inv.shared.meta_raw]

    ordered: list[TensorInfo] = []
    # shared tensors first (token_embd / output_norm / output)
    for t in inv.shared.tensors:
        ordered.append(t)
    for layer in inv.layers:
        for t in layer.tensors:
            ordered.append(t)

    sources = {t.name: t.file for t in ordered}
    res = write_gguf(out_path, meta_raw, ordered, sources, alignment=inv.shared.alignment, progress=progress)
    res["source_bytes"] = inv.total_bytes
    res["alignment"] = inv.shared.alignment
    res["sha256"] = _sha256_file(out_path)
    return res


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 23), b""):
            h.update(chunk)
    return h.hexdigest()


def tensor_role(name: str) -> str:
    if name in ("token_embd.weight", "output.weight", "output_norm.weight"):
        return "shared"
    # Qwen4 Engram / n-gram prediction tables: huge, sparse, and only touched on
    # n-gram hits.  They are deliberately kept on disk (L3) and never warmed.
    if ".ple_" in name or name.startswith("ple_"):
        return "engram"
    # Qwen4's 10.7 GiB per-layer token table (IQ4_NL, ~160M rows x 128).  It is
    # a sparse gather, not a dense matmul, so it must never be counted as a
    # resident attention buffer: keep it on host/disk like the Engram tables.
    if "per_layer_token_embd" in name:
        return "engram"
    # Built-in MTP / NextN head: tiny and latency-critical, always pinned to L1.
    if ".nextn." in name:
        return "mtp"
    if name.endswith("_exps.weight"):
        return "expert"
    if "shexp" in name:
        return "shared_expert"
    if "ffn_gate_inp" in name:
        return "router"
    if ".ssm_" in name or ".attn_qkv" in name or ".attn_gate" in name:
        return "ssm"
    if name.endswith("_norm.weight") or name.endswith("norm.weight") or ".ssm_a" in name:
        return "norm"
    return "attention"


def arch_report(inv: ModelInventory) -> dict:
    per_layer = []
    for l in inv.layers:
        exps = [t for t in l.tensors if t.name.endswith("_exps.weight")]
        dense = [t for t in l.tensors if not t.name.endswith("_exps.weight")]
        per_layer.append({
            "layer": l.index,
            "kind": l.kind,
            "file": os.path.basename(l.path),
            "size_bytes": l.size_bytes,
            "tensor_count": len(l.tensors),
            "expert_tensor_bytes": sum(t.nbytes for t in exps),
            "dense_tensor_bytes": sum(t.nbytes for t in dense),
            "expert_count": l.expert_count,
            "expert_dim": l.expert_dim,
            "expert_stride_bytes": l.expert_stride,
            "quant_types": sorted({t.type_name for t in l.tensors}),
            "tensors": [{"name": t.name, "dims": list(t.dims), "type": t.type_name,
                         "offset": t.offset, "bytes": t.nbytes} for t in l.tensors],
        })
    return {
        "architecture": inv.architecture,
        "hparams": inv.hparams,
        "total_bytes": inv.total_bytes,
        "tensor_count": len(inv.tensors),
        "warnings": inv.warnings,
        "shared": {
            "tensors": [{"name": t.name, "dims": list(t.dims), "type": t.type_name,
                         "bytes": t.nbytes} for t in inv.shared.tensors],
            "quant_types": sorted({t.type_name for t in inv.shared.tensors}),
        },
        "layers": per_layer,
        "kind_summary": {
            "ssm": sum(1 for l in inv.layers if l.kind == "ssm"),
            "attention": sum(1 for l in inv.layers if l.kind == "attention"),
        },
        "experts": {
            "count": inv.layers[0].expert_count,
            "top_k": inv.hparams.get("expert_used_count"),
            "expert_dim": inv.layers[0].expert_dim,
            "selective_read_supported": True,
            "note": ("Fused expert tensors are 3-D [n_embd, n_ff, n_expert]; each expert "
                     "occupies a contiguous byte range inside the tensor, so selective "
                     "per-expert reads are possible at the file level, but stock ggml "
                     "executes the fused tensor as a single allocation."),
        },
    }
