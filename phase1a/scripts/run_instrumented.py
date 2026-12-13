"""Phase 1A Phase 3: run instrumented build (vendor/build-perf).
Mode bench: llama-bench TG256 with GGML_PERF_OUT -> kernel-profiling/bench-perf.csv
Mode server: build-perf llama-server :1236 Q8BASE flags, warm + 2 completions,
graceful CTRL_C shutdown so atexit dumps server-perf.csv.
Overhead check: bench tg vs unpatched baseline median 35.07.
"""
from __future__ import annotations

import json
import os
import re
import signal
import statistics
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "phase1a", "results", "kernel-profiling")
os.makedirs(OUT, exist_ok=True)
BINDIR = os.path.join(ROOT, "vendor", "build-perf", "bin")
MODEL = os.path.join(ROOT, "models", "titan", "Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf")
MODE = sys.argv[1] if len(sys.argv) > 1 else "bench"


def bench_parse(out):
    pp = tg = None
    for ln in out.splitlines():
        m = re.search(r"\|\s*(pp2048|tg256)\s*\|\s*([\d.]+)", ln)
        if m:
            if m.group(1) == "pp2048":
                pp = float(m.group(2))
            else:
                tg = float(m.group(2))
    return pp, tg


def class_totals(csv_path):
    """Sum ns + counts per class across threads; also max-thread (critical path proxy)."""
    if not os.path.isfile(csv_path):
        return None
    tot, cnt, mx = {}, {}, {}
    for ln in open(csv_path, encoding="utf-8"):
        ln = ln.strip()
        if not ln or ln.startswith("thread"):
            continue
        th, cls, ms, n = ln.split(",")
        cls = int(cls)
        tot[cls] = tot.get(cls, 0.0) + float(ms)
        cnt[cls] = cnt.get(cls, 0) + int(n)
        mx[cls] = max(mx.get(cls, 0.0), float(ms))
    return {"sum_ms": {str(k): round(v, 3) for k, v in sorted(tot.items())},
            "count": {str(k): v for k, v in sorted(cnt.items())},
            "max_thread_ms": {str(k): round(v, 3) for k, v in sorted(mx.items())}}


def run_bench():
    csv_out = os.path.join(OUT, "bench-perf.csv")
    env = dict(os.environ, GGML_PERF_OUT=csv_out)
    args = [os.path.join(BINDIR, "llama-bench.exe"), "-m", MODEL, "-p", "2048", "-n", "256",
            "-r", "3", "-ngl", "99", "-ncmoe", "21", "-t", "8", "-b", "2048", "-ub", "512",
            "-ctk", "q8_0", "-ctv", "q8_0", "-fa", "on", "-ot", ".*per_layer_token_embd.*=CPU"]
    t0 = time.time()
    p = subprocess.run(args, capture_output=True, text=True, timeout=1200, env=env)
    out = (p.stdout or "") + (p.stderr or "")
    pp, tg = bench_parse(out)
    with open(os.path.join(OUT, "bench-perf.log"), "w", encoding="utf-8") as f:
        f.write(out)
    res = {"mode": "bench", "wall_s": round(time.time() - t0, 1), "pp2048": pp, "tg256": tg,
           "tg_overhead_vs_baseline35.07_pct": round((35.07 / tg - 1) * 100, 2) if tg else None,
           "csv": csv_out, "classes": class_totals(csv_out)}
    with open(os.path.join(OUT, "instrumented-bench.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    print(json.dumps(res, indent=1)[:2000], flush=True)
    return 0


def http_post(path, obj, timeout=900):
    req = urllib.request.Request("http://127.0.0.1:1236" + path, data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def run_server():
    csv_out = os.path.join(OUT, "server-perf.csv")
    env = dict(os.environ, GGML_PERF_OUT=csv_out)
    args = [os.path.join(BINDIR, "llama-server.exe"), "-m", MODEL, "--host", "127.0.0.1",
            "--port", "1236", "-c", "32768", "-b", "2048", "-ub", "512", "-ngl", "99",
            "-t", "8", "--threads-batch", "8", "-np", "1", "-ctk", "q8_0", "-ctv", "q8_0",
            "--jinja", "--metrics", "--slots", "--no-webui", "--fit", "off",
            "--spec-type", "draft-mtp", "--spec-draft-n-max", "3", "--backend-sampling",
            "-ncmoe", "21", "--lazy-mode", "on", "--cache-ram", "0", "-fa", "on",
            "-ot", ".*per_layer_token_embd.*=CPU"]
    logf = open(os.path.join(OUT, "server-perf.log"), "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(args, stdout=logf, stderr=subprocess.STDOUT, env=env,
                            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP, text=True)
    try:
        # wait ready via /health
        t0 = time.time()
        while time.time() - t0 < 900:
            try:
                with urllib.request.urlopen("http://127.0.0.1:1236/health", timeout=10) as r:
                    if r.status == 200:
                        break
            except Exception:
                pass
            if proc.poll() is not None:
                raise RuntimeError(f"server exited rc={proc.returncode}")
            time.sleep(3)
        prompt = "The quick brown fox jumps over the lazy dog. " * 220  # ~2K tokens
        measures = []
        http_post("/completions", {"prompt": prompt, "n_predict": 32, "temperature": 0.6,
                                   "cache_prompt": False})  # warm
        time.sleep(3)
        for label in ("short", "long"):
            npred = 400 if label == "long" else 200
            r = http_post("/completions", {"prompt": prompt, "n_predict": npred, "temperature": 0.6,
                                           "top_k": 20, "top_p": 0.95, "cache_prompt": False,
                                           "seed": 1000})
            t = r.get("timings") or {}
            dn, da = float(t.get("draft_n") or 0), float(t.get("draft_accepted") or 0)
            pn = float(t.get("predicted_n") or npred)
            tg = (t.get("predicted_per_second") or 0)
            passes = dn / 3.0 if dn else None
            measures.append({"label": label, "tg": tg, "predicted_n": pn, "draft_n": dn,
                             "draft_accepted": da,
                             "tok_per_pass": round(pn / passes, 2) if passes else None,
                             "pass_ms": round((pn / passes) / tg * 1000, 1) if passes and tg else None,
                             "timings": t})
            print(label, measures[-1], flush=True)
    finally:
        time.sleep(3)  # let periodic dump flush latest counters
        try:
            os.kill(proc.pid, signal.CTRL_C_EVENT)  # graceful -> atexit dump
        except Exception as e:
            print(f"ctrl_c failed ({e}); terminating", flush=True)
            proc.terminate()
        try:
            proc.wait(timeout=30)
        except Exception:
            proc.kill()  # periodic dump in perf build guarantees CSV exists
        logf.close()
    res = {"mode": "server", "measures": measures, "csv": csv_out,
           "csv_exists": os.path.isfile(csv_out), "classes": class_totals(csv_out)}
    with open(os.path.join(OUT, "instrumented-server.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, default=str)
    print(json.dumps({k: res[k] for k in ("mode", "csv_exists")}, indent=1), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(run_bench() if MODE == "bench" else run_server())
