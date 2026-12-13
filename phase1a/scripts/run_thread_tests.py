"""Phase 1A Phase 4: thread configs A(-t8) B(-t8+affinity 0x5555) C(-t16).
Identical llama-bench TG256 flags otherwise. 2 invocations x -r 5 per config.
Writes phase1a/results/thread-analysis/thread-tests.json. Run only when machine idle.
"""
from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "phase1a", "results", "thread-analysis")
os.makedirs(OUT, exist_ok=True)
BENCH = os.path.join(ROOT, "vendor", "build-b13016", "bin", "llama-bench.exe")
MODEL = os.path.join(ROOT, "models", "titan", "Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf")
BASE = ["-m", MODEL, "-p", "2048", "-n", "256", "-r", "5", "-ngl", "99", "-ncmoe", "21",
        "-b", "2048", "-ub", "512", "-ctk", "q8_0", "-ctv", "q8_0", "-fa", "on",
        "-ot", ".*per_layer_token_embd.*=CPU"]
CONFIGS = [
    ("A-t8", ["-t", "8"], None),
    ("B-t8-affinity5555", ["-t", "8"], [0, 2, 4, 6, 8, 10, 12, 14]),
    ("C-t16", ["-t", "16"], None),
]
N_INV = 2


def parse(out):
    import re
    pp = tg = None
    for ln in out.splitlines():
        m = re.search(r"\|\s*(pp2048|tg256)\s*\|\s*([\d.]+)\s*(?:±\s*([\d.]+))?", ln)
        if m:
            if m.group(1) == "pp2048":
                pp = float(m.group(2))
            else:
                tg = float(m.group(2))
    return pp, tg


def run_one(name, targs, affinity):
    vals_pp, vals_tg = [], []
    for i in range(1, N_INV + 1):
        proc = subprocess.Popen([BENCH] + BASE + targs, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True)
        if affinity:
            try:
                import ctypes
                k32 = ctypes.windll.kernel32
                h = k32.OpenProcess(0x0200 | 0x0400, False, proc.pid)  # SET_INFORMATION|QUERY
                mask = 0
                for c in affinity:
                    mask |= (1 << c)
                ok = bool(h) and bool(k32.SetProcessAffinityMask(h, ctypes.c_size_t(mask)))
                print(f"{name} inv{i}: affinity mask=0x{mask:x} ok={ok}", flush=True)
                if h:
                    k32.CloseHandle(h)
            except Exception as e:
                print(f"{name} inv{i}: affinity FAILED {e}", flush=True)
        out, _ = proc.communicate(timeout=1200)
        pp, tg = parse(out or "")
        if pp:
            vals_pp.append(pp)
        if tg:
            vals_tg.append(tg)
        print(f"{name} inv{i}: pp={pp} tg={tg}", flush=True)
        with open(os.path.join(OUT, f"{name}-inv{i}.log"), "w", encoding="utf-8") as f:
            f.write(out or "")
    def st(v):
        return {"median": round(statistics.median(v), 2), "min": round(min(v), 2),
                "max": round(max(v), 2), "n": len(v)} if v else {}
    return {"pp2048": st(vals_pp), "tg256": st(vals_tg),
            "pass_ms_from_tg_median": round(1000.0 / statistics.median(vals_tg), 2) if vals_tg else None}


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else ""
    res = {}
    for name, targs, aff in CONFIGS:
        if only and name != only:
            continue
        t0 = time.time()
        res[name] = run_one(name, targs, aff)
        res[name]["wall_s"] = round(time.time() - t0, 1)
        print(name, res[name], flush=True)
    with open(os.path.join(OUT, "thread-tests.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
