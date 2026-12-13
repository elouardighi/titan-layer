"""Phase 1B slot-pool step 1: routing frequency profile.
Launches build-perf server (GGML_NO_VNNI=1 not needed; routing identical),
runs representative completions (retrieval/json/prose via bench_matrix docs),
graceful shutdown. Frequencies land in phase1b/results/route-freq.csv
(periodic dump in ggml-cpu.c mul_mat_id).
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
OUT = os.path.join(ROOT, "phase1b", "results")
BINDIR = os.path.join(ROOT, "vendor", "build-perf", "bin")
MODEL = os.path.join(ROOT, "models", "titan", "Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf")
BASE = "http://127.0.0.1:1236"


def post(path, obj, timeout=1200):
    req = urllib.request.Request(BASE + path, data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def main():
    import bench_matrix as bm
    from titan_layer import hardware
    ncmoe = sys.argv[1] if len(sys.argv) > 1 else "21"
    route_out = os.path.join(OUT, f"route-freq-nc{ncmoe}.csv" if ncmoe != "21" else "route-freq.csv")
    env = dict(os.environ, LLAMA_ROUTE_OUT=route_out)
    args = [os.path.join(BINDIR, "llama-server.exe"), "-m", MODEL, "--host", "127.0.0.1",
            "--port", "1236", "-c", "32768", "-b", "2048", "-ub", "512", "-ngl", "99",
            "-t", "8", "--threads-batch", "8", "-np", "1", "-ctk", "q8_0", "-ctv", "q8_0",
            "--jinja", "--metrics", "--slots", "--no-webui", "--fit", "off",
            "--spec-type", "draft-mtp", "--spec-draft-n-max", "3", "--backend-sampling",
            "-ncmoe", ncmoe, "--lazy-mode", "on", "--cache-ram", "0", "-fa", "on",
            "-ot", ".*per_layer_token_embd.*=CPU"]
    logf = open(os.path.join(OUT, "route-server.log"), "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(args, stdout=logf, stderr=subprocess.STDOUT, env=env,
                            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP, text=True)
    tel = hardware.Telemetry(disk_letter="C", interval=0.5)
    try:
        t0 = time.time()
        while time.time() - t0 < 900:
            try:
                with urllib.request.urlopen(BASE + "/health", timeout=10) as r:
                    if r.status == 200:
                        break
            except Exception:
                pass
            if proc.poll() is not None:
                raise RuntimeError(f"exited rc={proc.returncode}")
            time.sleep(3)
        tel.start()
        tel.proc_pid = proc.pid
        time.sleep(1.0)
        # warm (also exercises routing)
        post("/completions", {"prompt": "Hello, how are you today? " * 40, "n_predict": 64,
                              "temperature": 0.6, "cache_prompt": False})
        jobs = []
        rp, _rc = bm.build_document(BASE, 8000 - 64 - 64, seed=1000 + 32768)
        jobs.append(("retrieval", rp + bm.RETRIEVAL_Q, 64, 0.0))
        jp, _jc = bm.build_document(BASE, 2000 - 400 - 64, seed=2000 + 32768)
        jobs.append(("json", jp + bm.JSON_Q, 400, 0.6))
        jobs.append(("prose", jp + bm.PROSE_Q, 400, 0.6))
        chat = ("You are a helpful assistant. Explain how photosynthesis works, "
                "step by step, in simple terms. " * 10)
        jobs.append(("chat", chat, 400, 0.6))
        for name, prompt, npred, temp in jobs:
            r = post("/completions", {"prompt": prompt, "n_predict": npred, "temperature": temp,
                                      "top_k": 20 if temp > 0 else 1, "top_p": 0.95,
                                      "cache_prompt": False, "seed": 7})
            t = r.get("timings") or {}
            print(f"{name}: tg={t.get('predicted_per_second')} pred_n={t.get('predicted_n')}", flush=True)
            time.sleep(2)
        time.sleep(3)
    finally:
        tel.stop()
        try:
            os.kill(proc.pid, signal.CTRL_C_EVENT)
        except Exception:
            pass
        try:
            proc.wait(timeout=30)
        except Exception:
            proc.kill()
        logf.close()
    print(f"route file: {route_out} exists={os.path.isfile(route_out)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
