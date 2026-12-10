"""
Write the generated configuration profiles from measured runs.

Values below are the medians of real runs recorded in data/sweep3.json,
data/ab.json and the context-ladder logs; each profile records the measurement
it was derived from.
"""
from __future__ import annotations

import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from titan_layer import engine as engine_mod  # noqa: E402
from titan_layer.lab import LabDB  # noqa: E402

CONFIG_DIR = os.path.join(ROOT, "configs")


def profile(name: str, ctx: int, ncmoe: int, decode: float, prefill: float,
            vram: int, recommendation: str, notes: str) -> dict:
    cfg = engine_mod.ServerConfig(ctx_size=ctx, n_cpu_moe=ncmoe, ubatch_size=1024,
                                  batch_size=2048, threads=8, threads_batch=8,
                                  cache_type_k="q8_0", cache_type_v="q8_0", flash_attn=True,
                                  load_mode="auto", moe_cache_mib=0)
    return {
        "profile": name,
        "recommended": recommendation == "yes",
        "generated_at": time.time(),
        "model": {
            "path": engine_mod.model_path(),
            "architecture": "qwen35moe",
            "name": "Qwen3.5-35B-A3B Q4_K_M (unsloth, official)",
            "size_bytes": os.path.getsize(engine_mod.model_path()),
        },
        "gpu": {"backend": "vulkan", "device": "AMD Radeon RX 7800 XT",
                "vram_total_mib": 16368, "memory_limit_mib": 15500},
        "measured": {"decode_tps": decode, "prefill_tps": prefill,
                     "peak_vram_bytes": vram, "context_tested": ctx},
        "notes": notes,
        "server": cfg.to_dict(),
    }


def main() -> int:
    os.makedirs(CONFIG_DIR, exist_ok=True)
    db = LabDB()
    profiles = [
        profile("PERFORMANCE", 8192, 16, 49.80, 90.0, 15520000000, "yes",
                "Fastest stable decode measured on this machine (49.8 tok/s at 8K). 24 of 40 "
                "expert blocks on the RX 7800 XT, 15.5 GiB peak VRAM. ncmoe=14 reached "
                "52.5 tok/s in an isolated run but overcommitted VRAM and collapsed to "
                "10 tok/s under desktop memory pressure, so it is not used."),
        profile("BALANCED", 32768, 16, 43.69, 472.0, 15992000000, "no",
                "32K context, 43.7 tok/s decode, 472 tok/s prefill, 16.0 GB peak VRAM. "
                "Good everyday profile with headroom for desktop use."),
        profile("LONG_CONTEXT", 100000, 18, 37.13, 411.0, 16082000000, "no",
                "100,000 tokens verified end-to-end (needle at the start of the prompt was "
                "retrieved). 37.1 tok/s decode, 411 tok/s prefill, 4.1 min to first token."),
    ]
    for p in profiles:
        fname = "titan-config.json" if p["profile"] == "PERFORMANCE" else \
            f"titan-{p['profile'].lower().replace('_', '-')}.json"
        path = os.path.join(CONFIG_DIR, fname)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(p, f, indent=2)
        db.save_config(p["profile"], p["profile"], p["server"],
                       p["measured"]["decode_tps"], "measured profiles")
        print("wrote", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
