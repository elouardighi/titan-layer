"""Phase 1A baseline: TG256 llama-bench x5 invocations (-r 3 each), built binary,
with live telemetry sampling (VRAM/RAM/pagefile/CPU peaks). Writes
phase1a/results/baseline/baseline.json + .txt. Read-only wrt production.
"""
from __future__ import annotations

import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from titan_layer import hardware  # noqa: E402

OUT = os.path.join(ROOT, "phase1a", "results", "baseline")
os.makedirs(OUT, exist_ok=True)
BENCH = os.path.join(ROOT, "vendor", "build-b13016", "bin", "llama-bench.exe")
MODEL = os.path.join(ROOT, "models", "titan", "Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf")
ARGS = ["-m", MODEL, "-p", "2048", "-n", "256", "-r", "3", "-ngl", "99", "-ncmoe", "21",
        "-t", "8", "-b", "2048", "-ub", "512", "-ctk", "q8_0", "-ctv", "q8_0", "-fa", "on",
        "-ot", ".*per_layer_token_embd.*=CPU"]
N_INV = 5


def parse_ts(out: str):
    pp = tg = None
    for ln in out.splitlines():
        m = re.search(r"\|\s*(pp2048|tg256)\s*\|\s*([\d.]+)\s*(?:±\s*([\d.]+))?", ln)
        if m:
            if m.group(1) == "pp2048":
                pp = (float(m.group(2)), float(m.group(3)) if m.group(3) else None)
            else:
                tg = (float(m.group(2)), float(m.group(3)) if m.group(3) else None)
    return pp, tg


def stats(vals):
    if not vals:
        return {}
    return {"median": round(statistics.median(vals), 2), "min": round(min(vals), 2),
            "max": round(max(vals), 2),
            "std": round(statistics.pstdev(vals), 2) if len(vals) > 1 else 0.0,
            "mean": round(statistics.mean(vals), 2), "n": len(vals)}


def main():
    tel = hardware.Telemetry(disk_letter="C", interval=0.5)
    tel.start()
    time.sleep(1.0)
    peaks = {"vram_gib": 0.0, "vram_proc_gib": 0.0, "ram_used_gib": 0.0, "cpu_pct": 0.0,
             "pagefile_free_min_gib": None}
    stop = threading.Event()

    def sampler():
        while not stop.is_set():
            try:
                s = tel.last  # Sample dataclass updated by Telemetry thread
                peaks["vram_gib"] = max(peaks["vram_gib"], s.vram_dedicated_bytes / 1024 ** 3)
                peaks["vram_proc_gib"] = max(peaks["vram_proc_gib"], s.vram_process_bytes / 1024 ** 3)
                peaks["ram_used_gib"] = max(peaks["ram_used_gib"], s.ram_used_bytes / 1024 ** 3)
                peaks["cpu_pct"] = max(peaks["cpu_pct"], float(s.cpu_percent or 0))
                try:
                    import psutil
                    pf = psutil.swap_memory().free / 1024 ** 3
                    peaks["pagefile_free_min_gib"] = min(peaks["pagefile_free_min_gib"] or 1e18, float(pf))
                except Exception:
                    pass
            except Exception:
                pass
            time.sleep(0.5)

    th = threading.Thread(target=sampler, daemon=True)
    th.start()
    runs = []
    for i in range(1, N_INV + 1):
        t0 = time.time()
        p = subprocess.run([BENCH] + ARGS, capture_output=True, text=True, timeout=1200)
        out = (p.stdout or "") + (p.stderr or "")
        pp, tg = parse_ts(out)
        row = {"invocation": i, "wall_s": round(time.time() - t0, 1), "rc": p.returncode,
               "pp2048": pp[0] if pp else None, "pp_std": pp[1] if pp else None,
               "tg256": tg[0] if tg else None, "tg_std": tg[1] if tg else None}
        runs.append(row)
        print(f"inv{i}: pp={row['pp2048']} tg={row['tg256']} wall={row['wall_s']}s", flush=True)
        with open(os.path.join(OUT, f"invocation{i}.log"), "w", encoding="utf-8") as f:
            f.write(out)
    stop.set()
    th.join(timeout=5)
    tel.stop()
    res = {"binary": BENCH, "args": ARGS, "runs": runs,
           "pp2048_stats": stats([r["pp2048"] for r in runs if r["pp2048"]]),
           "tg256_stats": stats([r["tg256"] for r in runs if r["tg256"]]),
           "pass_ms_from_tg_median": round(1000.0 / stats([r["tg256"] for r in runs if r["tg256"]])["median"], 2)
           if any(r["tg256"] for r in runs) else None,
           "peaks_during_all_runs": peaks}
    with open(os.path.join(OUT, "baseline.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    txt = (f"TG256 baseline (built b13016, -r 3 x{N_INV} invocations)\n"
           f"pp2048: {res['pp2048_stats']}\nTG256: {res['tg256_stats']}\n"
           f"pass time from tg median: {res['pass_ms_from_tg_median']} ms/token\nPeaks: {peaks}\n")
    with open(os.path.join(OUT, "baseline.txt"), "w", encoding="utf-8") as f:
        f.write(txt)
    print(txt, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
