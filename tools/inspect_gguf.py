"""Inspect a monolithic GGUF and emit the architecture report used by the UI."""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from titan_layer.gguf import read_gguf  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("gguf")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    g = read_gguf(args.gguf)
    arch = g.get("general.architecture")
    hparams = {k.split(".", 1)[1]: v for k, v in g.meta.items() if k.startswith(f"{arch}.")}
    layer_tensors: dict[int, list] = defaultdict(list)
    shared = []
    for t in g.tensors:
        if t.name.startswith("blk."):
            layer_tensors[int(t.name.split(".")[1])].append(t)
        else:
            shared.append(t)

    layers = []
    for idx in sorted(layer_tensors):
        ts = layer_tensors[idx]
        names = {t.name for t in ts}
        kind = "ssm" if any(".ssm_" in n for n in names) else "attention"
        exps = [t for t in ts if t.name.endswith("_exps.weight")]
        n_exp = exps[0].dims[-1] if exps else 0
        stride = exps[0].nbytes // n_exp if exps else 0
        layers.append({
            "layer": idx, "kind": kind, "size_bytes": sum(t.nbytes for t in ts),
            "tensor_count": len(ts),
            "expert_tensor_bytes": sum(t.nbytes for t in exps),
            "dense_tensor_bytes": sum(t.nbytes for t in ts if not t.name.endswith("_exps.weight")),
            "expert_count": n_exp, "expert_dim": 512 if exps else 0,
            "expert_stride_bytes": stride,
            "quant_types": sorted({t.type_name for t in ts}),
            "tensors": [{"name": t.name, "dims": list(t.dims), "type": t.type_name,
                         "offset": t.offset, "bytes": t.nbytes} for t in ts],
        })

    qtypes = Counter(t.type_name for t in g.tensors)
    exps = [t for t in g.tensors if t.name.endswith("_exps.weight")]
    report = {
        "architecture": arch,
        "hparams": hparams,
        "total_bytes": sum(t.nbytes for t in g.tensors),
        "tensor_count": len(g.tensors),
        "source": args.gguf,
        "shared": {
            "tensors": [{"name": t.name, "dims": list(t.dims), "type": t.type_name,
                         "bytes": t.nbytes} for t in shared],
            "quant_types": sorted({t.type_name for t in shared}),
        },
        "layers": layers,
        "kind_summary": {
            "ssm": sum(1 for l in layers if l["kind"] == "ssm"),
            "attention": sum(1 for l in layers if l["kind"] == "attention"),
        },
        "experts": {
            "count": int(hparams.get("expert_count", 0)),
            "top_k": hparams.get("expert_used_count"),
            "expert_dim": int(hparams.get("expert_feed_forward_length", 0)),
            "selective_read_supported": True,
            "note": ("Fused expert tensors are 3-D [n_embd, n_ff, n_expert]; each expert is a "
                     "contiguous byte range, but ggml allocates the fused tensor as one buffer."),
        },
        "quant_types": dict(qtypes),
        "warnings": [],
        "validation": {
            "tensor_ranges_inside_file": all(
                t.abs_offset + t.nbytes <= g.file_size for t in g.tensors),
            "layer_indices_contiguous": sorted(layer_tensors) == list(range(max(layer_tensors) + 1)),
            "attention_every_4_layers": [l["layer"] for l in layers if l["kind"] == "attention"]
                                        == list(range(3, max(layer_tensors) + 1, 4)),
        },
    }
    out = args.out or os.path.splitext(args.gguf)[0] + ".arch.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    print(f"{arch}: {len(layers)} blocks ({report['kind_summary']}), {len(g.tensors)} tensors, "
          f"{report['total_bytes']/1e9:.2f} GB")
    print("quant types:", dict(qtypes))
    print("validation:", report["validation"])
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
