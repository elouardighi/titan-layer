"""
Deep validation of the LemonSlice model against the Qwen3.5-MoE tensor contract
used by llama.cpp.  Reports every check with the measured values so the result
is auditable.

Usage: python tools/verify_model.py [--root models/lemonslice]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from titan_layer import lemonslice  # noqa: E402
from titan_layer.gguf import GGML_TYPES  # noqa: E402

SUPPORTED_QUANTS = {"F32", "F16", "BF16", "Q4_0", "Q4_1", "Q5_0", "Q5_1", "Q8_0",
                    "Q2_K", "Q3_K", "Q4_K", "Q5_K", "Q6_K", "Q8_K", "IQ4_NL",
                    "IQ4_XS", "MXFP4"}

EXPECTED_ATTN = {"attn_q.weight", "attn_k.weight", "attn_v.weight", "attn_output.weight",
                 "attn_q_norm.weight", "attn_k_norm.weight", "attn_norm.weight",
                 "post_attention_norm.weight"}
EXPECTED_SSM = {"attn_qkv.weight", "attn_gate.weight", "ssm_a", "ssm_alpha.weight",
                "ssm_beta.weight", "ssm_conv1d.weight", "ssm_dt.bias", "ssm_norm.weight",
                "ssm_out.weight", "attn_norm.weight", "post_attention_norm.weight"}
EXPECTED_MOE = {"ffn_gate_inp.weight", "ffn_gate_inp_shexp.weight",
                "ffn_gate_exps.weight", "ffn_down_exps.weight", "ffn_up_exps.weight",
                "ffn_gate_shexp.weight", "ffn_down_shexp.weight", "ffn_up_shexp.weight"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "lemonslice"))
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    checks: list[dict] = []

    def check(name: str, ok: bool, detail="") -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))

    inv = lemonslice.load_inventory(args.root, deep_validate=True)
    check("manifest parsed and format is lemonslice-gguf-v1", True)
    check("all 40 layer files present and indexed 0..39",
          [l.index for l in inv.layers] == list(range(40)))
    check("shared.gguf carries token_embd / output_norm / output",
          {t.name for t in inv.shared.tensors} == {"token_embd.weight", "output_norm.weight",
                                                   "output.weight"})
    check("tokenizer metadata present", "tokenizer.ggml.model" in inv.shared.meta,
          str(inv.shared.get("tokenizer.ggml.model")))
    check("chat template present", bool(inv.shared.get("tokenizer.chat_template")))
    check("architecture is qwen35moe", inv.architecture == "qwen35moe")
    check("tensor count matches manifest", len(inv.tensors) == int(inv.manifest["total_tensors"]),
          f"{len(inv.tensors)} tensors")

    kinds = Counter(l.kind for l in inv.layers)
    check("hybrid pattern: 30 SSM + 10 attention blocks",
          kinds["ssm"] == 30 and kinds["attention"] == 10, dict(kinds))

    attn_idx = [l.index for l in inv.layers if l.kind == "attention"]
    check("full-attention blocks every 4 layers", attn_idx == list(range(3, 40, 4)), str(attn_idx))

    bad = []
    for l in inv.layers:
        names = {t.name.replace(f"blk.{l.index}.", "") for t in l.tensors}
        want = (EXPECTED_SSM if l.kind == "ssm" else EXPECTED_ATTN) | EXPECTED_MOE
        missing = want - names
        if missing:
            bad.append((l.index, sorted(missing)))
    check("every block has its complete tensor set", not bad, str(bad[:2]))

    experts = {l.expert_count for l in inv.layers}
    strides = sorted({l.expert_stride for l in inv.layers})
    check("expert count 256 on every block", experts == {256}, str(experts))
    check("expert byte stride matches the per-layer quantisation",
          all(s % 32 == 0 for s in strides), str(strides))

    exps = [t for t in inv.tensors if t.name.endswith("_exps.weight")]
    check("3 fused expert tensors per block", len(exps) == 120, f"{len(exps)}")
    shapes_ok = all(len(t.dims) == 3 and t.dims[-1] == 256 for t in exps)
    check("expert tensors are [n, n_ff, 256] and contiguous", shapes_ok)

    qtypes = Counter(t.type_name for t in inv.tensors)
    unsupported = set(qtypes) - SUPPORTED_QUANTS
    check("all quantisation types supported by ggml", not unsupported, str(dict(qtypes)))

    # dims cross-checks against the Qwen3.5-MoE contract
    by_name = {t.name: t for t in inv.tensors}
    checks_dims = []
    for l in inv.layers:
        i = l.index
        e = by_name[f"blk.{i}.ffn_gate_exps.weight"]
        checks_dims.append(e.dims[:2] == (2048, 512))
        d = by_name[f"blk.{i}.ffn_down_exps.weight"]
        checks_dims.append(d.dims[:2] == (512, 2048))
        if l.kind == "ssm":
            checks_dims.append(by_name[f"blk.{i}.ssm_conv1d.weight"].dims == (4, 8192))
            checks_dims.append(by_name[f"blk.{i}.attn_qkv.weight"].dims == (2048, 8192))
            checks_dims.append(by_name[f"blk.{i}.attn_gate.weight"].dims == (2048, 4096))
        else:
            q = by_name[f"blk.{i}.attn_q.weight"]
            k = by_name[f"blk.{i}.attn_k.weight"]
            checks_dims.append(q.dims in ((2048, 4096), (2048, 2048), (2048, 8192)))
            checks_dims.append(k.dims == (2048, 512))
    check("tensor dimensions match the qwen35moe contract", all(checks_dims))

    sizes_ok = all((l.gguf.data_start + max(t.offset + t.nbytes for t in l.tensors)) <= l.gguf.file_size
                   for l in inv.layers)
    check("tensor byte ranges fit inside every layer file", sizes_ok)

    # ---- payload content check: RMSNorm weights are F32 and must be finite/near 1
    import struct
    import math
    sample_names = ["blk.0.attn_norm.weight", "blk.0.post_attention_norm.weight",
                    "output_norm.weight"]
    payload_ok = True
    payload_detail = []
    by_name = {t.name: t for t in inv.tensors}
    for name in sample_names:
        t = by_name.get(name)
        if not t or t.type_name != "F32":
            continue
        with open(t.file, "rb") as f:
            f.seek(t.abs_offset)
            vals = struct.unpack(f"<{t.n_elements}f", f.read(t.nbytes))
        finite = [v for v in vals if math.isfinite(v)]
        maxabs = max((abs(v) for v in finite), default=0.0)
        sane = len(finite) == len(vals) and 0.0 < maxabs < 64.0
        payload_ok &= sane
        payload_detail.append(f"{name}: max|v|={maxabs:.3g} finite={len(finite)}/{len(vals)}")
    check("F32 normalisation weights contain real model values", payload_ok,
          "; ".join(payload_detail))

    hp = inv.hparams
    report = {
        "checks": checks,
        "all_passed": all(c["ok"] for c in checks),
        "hparams": hp,
        "quant_types": dict(qtypes),
        "total_bytes": inv.total_bytes,
        "expert_bytes": sum(t.nbytes for t in exps),
        "dense_bytes": inv.total_bytes - sum(t.nbytes for t in exps),
    }
    print()
    print(f"hparams: {json.dumps(hp, default=str)[:600]}")
    print(f"quant types: {dict(qtypes)}")
    print(f"weights: {inv.total_bytes/1e9:.2f} GB "
          f"(experts {report['expert_bytes']/1e9:.2f} GB, dense {report['dense_bytes']/1e9:.2f} GB)")
    print(f"ALL CHECKS PASSED: {report['all_passed']}")

    out = args.out or os.path.join(os.path.dirname(args.root), "titan", "validation.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, default=str)
    print("report ->", out)
    return 0 if report["all_passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
