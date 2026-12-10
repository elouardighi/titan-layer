"""
Validate the LemonSlice repository and reconstruct a standard monolithic GGUF.

Nothing is re-quantised and no tensor is dropped: the output contains the same
733 tensors with byte-identical payloads, written in a canonical order with
32-byte alignment.  After writing, a sample of tensors is re-read from the
output and compared byte for byte with the source files.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from titan_layer import lemonslice  # noqa: E402
from titan_layer.gguf import read_gguf  # noqa: E402


def sha(path: str, offset: int, length: int) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        f.seek(offset)
        left = length
        while left:
            b = f.read(min(1 << 23, left))
            if not b:
                break
            h.update(b)
            left -= len(b)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("root", nargs="?", default=os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models", "lemonslice"))
    ap.add_argument("--out", default=None)
    ap.add_argument("--verify-samples", type=int, default=24)
    ap.add_argument("--no-repack", action="store_true")
    args = ap.parse_args()

    t0 = time.time()
    print(f"[1/4] validating {args.root}")
    inv = lemonslice.load_inventory(args.root, deep_validate=True)
    out_dir = os.path.dirname(args.out) if args.out else os.path.join(
        os.path.dirname(args.root), "titan")
    os.makedirs(out_dir, exist_ok=True)
    base = os.path.join(out_dir, "qwen3.5-35b-a3b-q4_k_m")
    report_path = base + ".arch.json"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(lemonslice.arch_report(inv), f, indent=1)
    print(f"      validated {len(inv.layers)} layers / {len(inv.tensors)} tensors / "
          f"{inv.total_bytes/1e9:.2f} GB, report -> {report_path}")

    with open(base + ".inventory.json", "w", encoding="utf-8") as f:
        json.dump({
            "manifest": inv.manifest,
            "architecture": inv.architecture,
            "hparams": inv.hparams,
            "total_bytes": inv.total_bytes,
            "tensors": [{"name": t.name, "dims": list(t.dims), "type": t.type_name,
                         "bytes": t.nbytes, "file": os.path.basename(t.file),
                         "offset_in_file": t.offset} for t in inv.tensors],
        }, f, indent=1)

    if args.no_repack:
        print("done (no repack requested)")
        return 0

    out = args.out or (base + ".gguf")
    print(f"[2/4] repacking -> {out}")
    last = [0.0]

    def progress(done: int, total: int, name: str) -> None:
        now = time.time()
        if now - last[0] > 2:
            last[0] = now
            print(f"      {done/1e9:5.2f}/{total/1e9:5.2f} GB  {name[:52]}", flush=True)

    res = lemonslice.repack(inv, out, progress=progress)
    print(f"      wrote {res['file_size']/1e9:.2f} GB in {time.time()-t0:.0f}s "
          f"(data {res['data_size']/1e9:.2f} GB, sha256 {res['sha256'][:16]}…)")

    print("[3/4] re-reading output header")
    g = read_gguf(out)
    assert len(g.tensors) == len(inv.tensors), "tensor count changed"
    assert g.get("general.architecture") == inv.architecture
    assert g.get("tokenizer.ggml.model") == inv.shared.get("tokenizer.ggml.model")

    print(f"[4/4] verifying {args.verify_samples} random tensor payloads against source")
    rng = random.Random(7)
    probe = rng.sample(inv.tensors, min(args.verify_samples, len(inv.tensors)))
    dst = {t.name: t for t in g.tensors}
    for t in probe:
        d = dst[t.name]
        a = sha(t.file, t.offset + t.file_data_start, t.nbytes)
        b = sha(out, d.offset + d.file_data_start, d.nbytes)
        if a != b:
            print(f"  MISMATCH {t.name}")
            return 2
    total_src = sum(t.nbytes for t in inv.tensors)
    total_dst = sum(t.nbytes for t in g.tensors)
    assert total_src == total_dst, f"payload total differs {total_src} != {total_dst}"
    print(f"      OK: {len(probe)} tensors byte-identical, payload total {total_dst/1e9:.3f} GB")

    meta = {
        "source_root": args.root,
        "monolithic": out,
        "sha256": res["sha256"],
        "tensor_count": len(g.tensors),
        "data_bytes": total_dst,
        "created": time.time(),
        "repack_seconds": round(time.time() - t0, 1),
    }
    with open(base + ".repack.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1)
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
