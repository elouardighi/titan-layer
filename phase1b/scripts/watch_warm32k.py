"""Watcher: wait for 'Scam With Your Friends' to close (default up to 4h), then
load TITAN Q8BASE @32K via gateway API + full warm + verification measures.
Usage: python watch_warm32k.py [wait_seconds]
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
APP = "http://127.0.0.1:1234"
BASE = "http://127.0.0.1:1235"
WAIT_MAX = int(sys.argv[1]) if len(sys.argv) > 1 else 14400  # 4 hours default


def post(path, obj, timeout=300):
    req = urllib.request.Request(APP + path, data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def get(path, timeout=60):
    with urllib.request.urlopen(APP + path, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def game_running():
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-Process -Name 'Scam With Your Friends' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id"],
        capture_output=True, text=True, timeout=60)
    return bool((out.stdout or "").strip())


def main():
    print(f"watcher: waiting up to {WAIT_MAX}s for game to close...", flush=True)
    t0 = time.time()
    while game_running() and time.time() - t0 < WAIT_MAX:
        time.sleep(20)
    if game_running():
        print(f"watcher: timeout after {WAIT_MAX}s, game still running - aborting", flush=True)
        return 1
    print(f"game gone after {round(time.time() - t0)}s; loading Q8BASE 32K...", flush=True)
    time.sleep(10)
    try:
        post("/api/engine/stop", {})
    except Exception as e:
        print("stop:", e, flush=True)
    time.sleep(3)
    cfg = {"ctx_size": 32768, "cache_type_k": "q8_0", "cache_type_v": "q8_0", "n_cpu_moe": 21,
           "ubatch_size": 512, "spec_type": "draft-mtp", "spec_draft_n_max": 3,
           "backend_sampling": True}
    r = post("/api/engine/load", {"config": cfg})
    c = r.get("config") or {}
    print(f"load pid={(r.get('result') or {}).get('pid')} ctx={c.get('ctx_size')} ncmoe={c.get('n_cpu_moe')}", flush=True)
    t0 = time.time()
    while time.time() - t0 < 600:
        st = get("/api/status")
        if st.get("engine", {}).get("ready"):
            break
        time.sleep(5)
    print("ready; waiting warm...", flush=True)
    t0 = time.time()
    while time.time() - t0 < 900:
        w = (get("/api/brain").get("warm") or {})
        if not w.get("active") and (w.get("target") or 0) > 0 and (w.get("bytes") or 0) >= (w.get("target") or 0):
            print(f"warm complete: {w.get('bytes')} @ {w.get('rate_mbps')} MB/s", flush=True)
            break
        time.sleep(3)
    time.sleep(10)
    import bench_matrix as bm
    from titan_layer import hardware
    tel = hardware.Telemetry(disk_letter="C", interval=1.0)
    tel.start()
    time.sleep(1.2)
    try:
        doc, codes = bm.build_document(BASE, 8000 - 64 - 64, seed=1000 + 32768)
        for i in (1, 2):
            m = bm.measure(BASE, tel, doc + bm.RETRIEVAL_Q, 64, False, 0.0, 1, 1.0)
            out = m.get("output") or ""
            print(f"retrieval{i}: pp={m.get('prefill_tps')} tg={m.get('decode_tps')} "
                  f"acc={m.get('accept_pct')} pages={m.get('peak_pages_input')} "
                  f"needle={sum(1 for c in codes if c in out)}/3", flush=True)
    finally:
        tel.stop()
    st = get("/api/status")
    print(f"LEFT: engine={st.get('engine', {}).get('state')} ready={st.get('engine', {}).get('ready')} "
          f"ctx={st.get('config', {}).get('ctx_size')}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
