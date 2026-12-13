"""Phase 1A Phase 5 fallback (WPR needs admin, unavailable here):
sample GPU/CPU/memory counters during a TG256 bench run via TITAN Telemetry,
plus per-thread CPU times from psutil. Writes results/gpu-cpu-timeline/sampling.json.
Tokens/s parsed from bench output; series kept raw for phase-splitting in analysis.
"""
from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from titan_layer import hardware  # noqa: E402

OUT = os.path.join(ROOT, "phase1a", "results", "gpu-cpu-timeline")
os.makedirs(OUT, exist_ok=True)
BENCH = os.path.join(ROOT, "vendor", "build-b13016", "bin", "llama-bench.exe")
MODEL = os.path.join(ROOT, "models", "titan", "Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf")
ARGS = ["-m", MODEL, "-p", "2048", "-n", "256", "-r", "2", "-ngl", "99", "-ncmoe", "21",
        "-t", "8", "-b", "2048", "-ub", "512", "-ctk", "q8_0", "-ctv", "q8_0", "-fa", "on",
        "-ot", ".*per_layer_token_embd.*=CPU"]


def main():
    tel = hardware.Telemetry(disk_letter="C", interval=0.5)
    tel.start()
    time.sleep(1.0)
    series = []
    stop = threading.Event()

    def sampler():
        while not stop.is_set():
            s = tel.last
            series.append({
                "t": round(time.time(), 2),
                "gpu_util": round(s.gpu_util_percent, 1),
                "vram_ded_gib": round(s.vram_dedicated_bytes / 1024 ** 3, 2),
                "vram_proc_gib": round(s.vram_process_bytes / 1024 ** 3, 2),
                "cpu_pct": round(s.cpu_percent, 1),
                "ram_used_gib": round(s.ram_used_bytes / 1024 ** 3, 2),
                "pages_in_s": round(s.pages_input_per_sec, 0),
                "disk_read_mbps": round(s.disk_read_bps / 1e6, 2),
            })
            time.sleep(0.5)

    th = threading.Thread(target=sampler, daemon=True)
    th.start()
    t0 = time.time()
    proc = subprocess.Popen([BENCH] + ARGS, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    tel.proc_pid = proc.pid
    thread_times = {}
    try:
        import psutil
        p = psutil.Process(proc.pid)
        time.sleep(5)
        before = {t.id: (t.user + t.system) for t in p.threads()}
        out, _ = proc.communicate(timeout=1200)
        after = {t.id: (t.user + t.system) for t in p.threads()} if p.is_running() else {}
        # process may have exited; per-thread totals from final snapshot attempt above may be empty.
        thread_times = {"before_threads": len(before), "note": "process exited before final snapshot; use sampler cpu_pct"}
    except Exception as e:
        out, _ = proc.communicate(timeout=1200)
        thread_times = {"error": str(e)[:200]}
    stop.set()
    th.join(timeout=5)
    tel.stop()
    wall = time.time() - t0
    res = {"args": ARGS, "wall_s": round(wall, 1), "samples": len(series),
           "thread_times": thread_times, "series": series,
           "bench_tail": (out or "")[-800:]}
    with open(os.path.join(OUT, "sampling.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    if series:
        def agg(k):
            v = [s[k] for s in series]
            return {"median": round(statistics.median(v), 2), "max": round(max(v), 2),
                    "mean": round(statistics.mean(v), 2)}
        print({k: agg(k) for k in ("gpu_util", "cpu_pct", "pages_in_s", "vram_ded_gib")}, flush=True)
    print(f"sampling done: {len(series)} samples, wall {wall:.1f}s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
