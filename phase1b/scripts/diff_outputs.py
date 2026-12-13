"""Phase 1B correctness: deterministic temp0 output diff between two server binaries.
Usage: python diff_outputs.py <bindir> <label>  (writes phase1b/results/out-<label>.txt)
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
OUT = os.path.join(ROOT, "phase1b", "results")
MODEL = os.path.join(ROOT, "models", "titan", "Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf")
BINDIR, LABEL = sys.argv[1], sys.argv[2]
BASE = "http://127.0.0.1:1236"
PROMPT = ("The history of the Roman empire spans many centuries. "
          "Trade networks connected distant provinces, and Roman law influenced "
          "legal systems across Europe. Writers such as Tacitus recorded the "
          "reigns of emperors, their campaigns, and the daily life of citizens. ")


def post(path, obj, timeout=900):
    req = urllib.request.Request(BASE + path, data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def main():
    env = dict(os.environ)
    args = [os.path.join(BINDIR, "llama-server.exe"), "-m", MODEL, "--host", "127.0.0.1",
            "--port", "1236", "-c", "32768", "-b", "2048", "-ub", "512", "-ngl", "99",
            "-t", "8", "--threads-batch", "8", "-np", "1", "-ctk", "q8_0", "-ctv", "q8_0",
            "--jinja", "--metrics", "--slots", "--no-webui", "--fit", "off",
            "--spec-type", "draft-mtp", "--spec-draft-n-max", "3", "--backend-sampling",
            "-ncmoe", "21", "--lazy-mode", "on", "--cache-ram", "0", "-fa", "on",
            "-ot", ".*per_layer_token_embd.*=CPU"]
    logf = open(os.path.join(OUT, f"diff-server-{LABEL}.log"), "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(args, stdout=logf, stderr=subprocess.STDOUT, env=env,
                            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP, text=True)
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
        r = post("/completions", {"prompt": PROMPT * 20, "n_predict": 200, "temperature": 0.0,
                                  "top_k": 1, "seed": 42, "cache_prompt": False})
        text = r.get("content") or ""
        with open(os.path.join(OUT, f"out-{LABEL}.txt"), "w", encoding="utf-8") as f:
            f.write(text)
        print(f"{LABEL}: chars={len(text)} tokens={(r.get('timings') or {}).get('predicted_n')}", flush=True)
    finally:
        try:
            os.kill(proc.pid, signal.CTRL_C_EVENT)
        except Exception:
            pass
        try:
            proc.wait(timeout=30)
        except Exception:
            proc.kill()
        logf.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
