"""Phase 1B server-mode A/B: launch given llama-server binary dir on :1236 with
Q8BASE flags, warm, measure short/long completions (tg, pass ms, draft stats),
needle retrieval via bench_matrix, and (if GGML_PERF_OUT set by build) class CSV.
Usage: python ab_server.py <bindir> <label>
Writes phase1b/results/ab-<label>.json and appends phase1b/LOG.md.
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
OUT = os.path.join(ROOT, "phase1b", "results")
os.makedirs(OUT, exist_ok=True)
LOG = os.path.join(ROOT, "phase1b", "LOG.md")
MODEL = os.path.join(ROOT, "models", "titan", "Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf")
BINDIR = sys.argv[1]
LABEL = sys.argv[2] if len(sys.argv) > 2 else "run"
BASE = "http://127.0.0.1:1236"


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] [{LABEL}] {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def http_post(path, obj, timeout=900):
    req = urllib.request.Request(BASE + path, data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def class_totals(csv_path):
    if not os.path.isfile(csv_path):
        return None
    tot, cnt = {}, {}
    for ln in open(csv_path, encoding="utf-8"):
        ln = ln.strip()
        if not ln or ln.startswith("thread"):
            continue
        th, cls, ms, n = ln.split(",")
        tot[int(cls)] = tot.get(int(cls), 0.0) + float(ms)
        cnt[int(cls)] = cnt.get(int(cls), 0) + int(n)
    return {"sum_ms": {str(k): round(v, 1) for k, v in sorted(tot.items())},
            "count": {str(k): v for k, v in sorted(cnt.items())}}


def main():
    import bench_matrix as bm
    from titan_layer import hardware
    hb = bm.Heartbeat(os.path.join(ROOT, "data", "bench", "heartbeat.json"))
    hb.set("ab load", f"{LABEL} bindir={BINDIR}")
    csv_out = os.path.join(OUT, f"perf-{LABEL}.csv")
    env = dict(os.environ, GGML_PERF_OUT=csv_out,
               GGML_SCHED_OUT=os.path.join(OUT, f"sched-{LABEL}.csv"))
    if os.environ.get("AB_STATIC"):
        env["LLAMA_MOE_CACHE_STATIC"] = os.environ["AB_STATIC"]
    _ctx = os.environ.get("AB_CTX", "32768")
    _dmax = os.environ.get("AB_DMAX", "3")
    _kv = os.environ.get("AB_KV", "q8_0")
    args = [os.path.join(BINDIR, "llama-server.exe"), "-m", MODEL, "--host", "127.0.0.1",
            "--port", "1236", "-c", _ctx, "-b", os.environ.get("AB_BATCH", "2048"),
            "-ub", os.environ.get("AB_UB", "512"), "-ngl", "99",
            "-t", "8", "--threads-batch", "8", "-np", "1", "-ctk", _kv, "-ctv", _kv,
            "--jinja", "--metrics", "--slots", "--no-webui", "--fit", "off",
            "-ncmoe", os.environ.get("AB_NCMOE", "21"), "--lazy-mode", "on", "--cache-ram", "0", "-fa", "on",
            "-ot", ".*per_layer_token_embd.*=CPU"]
    if _dmax != "0":
        args += ["--spec-type", "draft-mtp", "--spec-draft-n-max", _dmax, "--backend-sampling"]
    if os.environ.get("AB_MOE_MIB"):
        args += ["--moe-cache-mib", os.environ["AB_MOE_MIB"],
                 "--moe-cache-cpu-share", os.environ.get("AB_MOE_CPU_SHARE", "1.0")]
    logf = open(os.path.join(OUT, f"server-{LABEL}.log"), "w", encoding="utf-8", errors="replace")
    proc = subprocess.Popen(args, stdout=logf, stderr=subprocess.STDOUT, env=env,
                            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP, text=True)
    res = {"label": LABEL, "bindir": BINDIR, "measures": {}}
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
                raise RuntimeError(f"server exited rc={proc.returncode}; see server-{LABEL}.log")
            time.sleep(3)
        tel.start()
        tel.proc_pid = proc.pid
        time.sleep(1.0)
        prompt = "The quick brown fox jumps over the lazy dog. " * 220
        http_post("/completions", {"prompt": prompt, "n_predict": 32, "temperature": 0.6,
                                   "cache_prompt": False})
        time.sleep(3)
        for label, npred in (("short", 200), ("long", 400)):
            hb.set("ab measure", f"{LABEL} pass1 {label}")
            r = http_post("/completions", {"prompt": prompt, "n_predict": npred, "temperature": 0.6,
                                           "top_k": 20, "top_p": 0.95, "cache_prompt": False,
                                           "seed": 1000})
            t = r.get("timings") or {}
            dn = float(t.get("draft_n") or 0)
            pn = float(t.get("predicted_n") or npred)
            tg = float(t.get("predicted_per_second") or 0)
            passes = dn / 3.0 if dn else None
            res["measures"][label] = {
                "tg": tg, "predicted_n": pn, "draft_n": dn,
                "draft_n_accepted": float(t.get("draft_n_accepted") or 0),
                "tok_per_pass": round(pn / passes, 2) if passes else None,
                "pass_ms": round((pn / passes) / tg * 1000, 1) if passes and tg else None,
                "pp_tps": t.get("prompt_per_second")}
            log(f"{label}: tg={tg:.2f} pass_ms={res['measures'][label]['pass_ms']}")
        # needle check (retrieval, temp 0) via bench_matrix on this server
        doc, codes = bm.build_document(BASE, 8000 - 64 - 64, seed=1000 + 32768)
        m = bm.measure(BASE, tel, doc + bm.RETRIEVAL_Q, 64, False, 0.0, 1, 1.0)
        out = m.get("output") or ""
        res["needle"] = {"pp": m.get("prefill_tps"), "tg": m.get("decode_tps"),
                         "found": sum(1 for c in codes if c in out), "of": 3}
        log(f"needle: {res['needle']}")
        s = tel.last
        res["vram"] = {"dedicated_gib": round(s.vram_dedicated_bytes / 1024 ** 3, 2),
                       "process_gib": round(s.vram_process_bytes / 1024 ** 3, 2)}
    finally:
        tel.stop()
        time.sleep(3)
        try:
            os.kill(proc.pid, signal.CTRL_C_EVENT)
        except Exception:
            pass
        try:
            proc.wait(timeout=30)
        except Exception:
            proc.kill()
        logf.close()
    # Remote-visible rows (data/bench/abshift/abshift.jsonl)
    try:
        abdir = os.path.join(ROOT, "data", "bench", "abshift")
        os.makedirs(abdir, exist_ok=True)
        with open(os.path.join(abdir, "abshift.jsonl"), "a", encoding="utf-8") as f:
            for cell, m in (res.get("measures") or {}).items():
                f.write(json.dumps({
                    "run_key": f"{LABEL} pass1 {cell}", "config": LABEL, "pass": 1, "cell": cell,
                    "ts": time.time(), "ctx": int(os.environ.get("AB_CTX", "32768")),
                    "pp_tps": m.get("pp_tps"), "tg_tps": m.get("tg"),
                    "accept_pct": (round(100.0 * m["draft_n_accepted"] / m["draft_n"], 1)
                                   if m.get("draft_n") else None),
                    "peak_vram_gib": (res.get("vram") or {}).get("process_gib"),
                    "ok": True}) + "\n")
            if res.get("needle"):
                f.write(json.dumps({
                    "run_key": f"{LABEL} pass1 needle", "config": LABEL, "pass": 1, "cell": "needle",
                    "ts": time.time(), "pp_tps": res["needle"].get("pp"), "tg_tps": res["needle"].get("tg"),
                    "needle_found": res["needle"].get("found"), "ok": True}) + "\n")
    except Exception as e:
        print(f"abshift append failed: {e}", flush=True)
    hb.set("ab done", LABEL)
    res["perf_classes"] = class_totals(csv_out)
    with open(os.path.join(OUT, f"ab-{LABEL}.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, default=str)
    log(f"DONE tg_long={res['measures'].get('long', {}).get('tg')} needle={res.get('needle')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
