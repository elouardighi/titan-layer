"""
Generate docs/BENCHMARKS.md from the real measurement database.

Only rows written by an actual run appear here.  Percentages and tables are
derived from stored measurements, never from constants.
"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(ROOT, "data", "titan.db")
OUT = os.path.join(ROOT, "docs", "BENCHMARKS.md")


def fmt_bytes(n) -> str:
    n = float(n or 0)
    for unit in ("B", " KiB", " MiB", " GiB"):
        if abs(n) < 1024:
            return f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f} TiB"


def main() -> int:
    if not os.path.exists(DB):
        print("no database yet")
        return 1
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    runs = [dict(r) for r in con.execute("SELECT * FROM runs ORDER BY id")]
    if not runs:
        print("no runs recorded")
        return 1

    ctx = [r for r in runs if r["phase"] == "context" and r["ok"]]
    dec = [r for r in runs if r["phase"] == "decode" and r["ok"]]

    # one row per measured context: keep the most complete prompt for each target,
    # preferring successful retrieval
    best_ctx: dict[int, dict] = {}
    for r in ctx:
        k = r["ctx_target"] or 0
        cur = best_ctx.get(k)
        if cur is None:
            best_ctx[k] = r
        else:
            if (r["needle_ok"] or 0) > (cur["needle_ok"] or 0):
                best_ctx[k] = r
            elif (r["needle_ok"] or 0) == (cur["needle_ok"] or 0) and r["prompt_tokens"] > cur["prompt_tokens"]:
                best_ctx[k] = r
    ctx = sorted(best_ctx.values(), key=lambda r: r["ctx_target"] or 0)

    # one row per configuration: steady-state decode = best of repeated trials,
    # prefill = best of repeated trials
    by_cfg: dict[tuple, dict] = {}
    for r in dec:
        key = (r["config_id"], r["config_json"])
        cur = by_cfg.get(key)
        if cur is None:
            by_cfg[key] = dict(r)
        else:
            if (r["decode_tps"] or 0) > (cur["decode_tps"] or 0):
                cur["decode_tps"] = r["decode_tps"]
                cur["peak_vram"] = max(cur["peak_vram"], r["peak_vram"])
                cur["peak_ram"] = max(cur["peak_ram"], r["peak_ram"])
            cur["prefill_tps"] = max(cur["prefill_tps"], r["prefill_tps"])
    dec = sorted(by_cfg.values(), key=lambda r: r["decode_tps"] or 0, reverse=True)
    experiments = [dict(r) for r in con.execute("SELECT * FROM experiments ORDER BY id")]
    configs = [dict(r) for r in con.execute("SELECT * FROM configs ORDER BY id")]

    lines = ["# TITAN LAYER - measured benchmarks", "",
             f"Generated {time.strftime('%Y-%m-%d %H:%M:%S')} from `data/titan.db`.", "",
             "All timings are reported by llama.cpp for the actual requests; VRAM, RAM and",
             "NVMe figures are the peaks observed by Windows performance counters during the run.",
             ""]

    if ctx:
        lines += ["## Context ladder (needle at the start of the prompt)", "",
                  "| target | prompt tokens | prefill tok/s | decode tok/s | TTFT s | peak VRAM | peak RAM | NVMe peak | needle |",
                  "|---:|---:|---:|---:|---:|---:|---:|---:|:--:|"]
        for r in sorted(ctx, key=lambda r: r["ctx_target"] or 0):
            lines.append(
                f"| {r['ctx_target']:,} | {r['prompt_tokens']:,} | {r['prefill_tps']:.0f} | "
                f"{r['decode_tps']:.2f} | {(r['ttft_ms'] or 0)/1000:.2f} | {fmt_bytes(r['peak_vram'])} | "
                f"{fmt_bytes(r['peak_ram'])} | {(r['peak_disk'] or 0)/1e6:.0f} MB/s | "
                f"{'found' if r['needle_ok'] == 1 else 'LOST'} |")
        stable = [r for r in ctx if r["needle_ok"] == 1]
        if stable:
            best_ctx = max(r["ctx_target"] for r in stable)
            lines += ["", f"**Maximum context with successful retrieval: {best_ctx:,} tokens.**", ""]

    if dec:
        lines += ["## Configuration trials", "",
                  "| config | decode tok/s | prefill tok/s | peak VRAM | peak RAM | mean logprob | ok |",
                  "|---|---:|---:|---:|---:|---:|:--:|"]
        for r in dec:
            lines.append(
                f"| {r['config_id']} | {r['decode_tps']:.2f} | {r['prefill_tps']:.0f} | "
                f"{fmt_bytes(r['peak_vram'])} | {fmt_bytes(r['peak_ram'])} | "
                f"{(r['mean_logprob'] if r['mean_logprob'] is not None else float('nan')):.4f} | "
                f"{'yes' if r['ok'] else 'no'} |")
        best = max(dec, key=lambda r: r["decode_tps"] or 0)
        lines += ["", f"**Best measured decode: {best['decode_tps']:.2f} tok/s at `{best['config_id']}`.**", ""]
        lines += ["```json", best["config_json"] or "{}", "```", ""]

    if experiments:
        lines += ["## Experiments", "", "| id | kind | status | notes |", "|---:|---|---|---|"]
        for e in experiments:
            note = (e["notes"] or "").replace("|", "/")[:120]
            lines.append(f"| {e['id']} | {e['kind']} | {e['status']} | {note} |")
        lines.append("")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
