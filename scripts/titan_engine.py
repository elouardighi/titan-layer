"""TITAN ENGINE Phase 1 prototype harness (AMD Vulkan, Windows).

Tests, on the frozen 32K gate suite, only config-level AMD/Vulkan levers that
llama.cpp b13016 actually exposes. No kernel rewrite is claimed here.

Configs are compared against the locked Q8BASE / BASE32 medians already in
data/bench/engine32/engine32.jsonl. This script is resume-safe and writes
data/bench/titan_engine/titan_engine.jsonl.

Phase 1 candidates:
  Q8UB1024      q8_0 nc21 d3 ub1024 -bs           (combine two measured wins)
  Q8UB1024-dub  q8_0 nc21 d3 ub1024 -bs draft_n_ubatch=256
  Q8UB1024-poll q8_0 nc21 d3 ub1024 -bs poll=100 poll_batch=1
  Q8UB1024-psplit q8_0 nc21 d3 ub1024 -bs p_split=0.25

All runs: fresh load via TITAN Engine, orphan kill, full Brain warm (100%),
3 passes x 6 cells (retrieval1/2 8k/64, json1/2 + prose1/2 2k/400).
Promotion (checked in summary): median tg > Q8BASE 62.20 AND r2 pp >= Q8BASE 308.55
AND peakP <= 14.50 GiB. Otherwise CAND4 default stays.
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import bench_matrix as bm  # noqa: E402
from titan_layer import engine as engine_mod, hardware  # noqa: E402
from titan_layer.brain import Brain  # noqa: E402

OUT = os.path.join(ROOT, "data", "bench", "titan_engine")
os.makedirs(OUT, exist_ok=True)
JSONL = os.path.join(OUT, "titan_engine.jsonl")
LOG = os.path.join(OUT, "titan_engine.log")
HOST, PORT = "127.0.0.1", 1235
BASE = f"http://{HOST}:{PORT}"
CTX = 32768
N = 3


def log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


DONE = set()
if os.path.isfile(JSONL):
    for ln in open(JSONL, encoding="utf-8"):
        ln = ln.strip()
        if ln:
            try:
                DONE.add(json.loads(ln).get("run_key", ""))
            except Exception:  # noqa: BLE001
                pass


def save(row: dict) -> None:
    with open(JSONL, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, default=str) + "\n")
        f.flush()
    DONE.add(row["run_key"])


# key, extra_args (beyond tensor overrides + --backend-sampling via cfg flag)
CONFIGS = [
    ("Q8UB1024", []),
    ("Q8UB1024-dub256", ["--spec-draft-n-ubatch", "256"]),
    ("Q8UB1024-poll100", ["--poll", "100", "--poll-batch", "1"]),
    ("Q8UB1024-psplit25", ["--spec-draft-p-split", "0.25"]),
]


class S:
    def __init__(self):
        self.telemetry = hardware.Telemetry(disk_letter="C", interval=1.0)
        self.telemetry.start()
        time.sleep(1.2)
        self.brain = Brain()
        self.brain.load(engine_mod.model_path())
        self.engine = engine_mod.Engine(log=lambda n, d: None)
        self.engine.telemetry = self.telemetry
        self.hb = bm.Heartbeat(os.path.join(ROOT, "data", "bench", "heartbeat.json"))
        self.doc_cache = {}
        self.load_info = {}

    def load(self, key, extra):
        bm.kill_port(PORT)
        engine_mod.kill_orphan_llama_servers(log=lambda n, d: log(f"orphan: {n} {d}"))
        self.hb.set("titan-engine load", f"{key} ctx={CTX} q8_0 nc21 ub1024 -bs extra={extra}")
        cfg = engine_mod.ServerConfig(
            ctx_size=CTX, n_gpu_layers=99, n_cpu_moe=21,
            cache_type_k="q8_0", cache_type_v="q8_0", flash_attn=True,
            batch_size=4096, ubatch_size=1024, threads=8, threads_batch=8,
            parallel=1, spec_type="draft-mtp", spec_draft_n_max=3,
            spec_draft_p_min=-1.0, backend_sampling=True,
            moe_cache_mib=0, moe_cache_cpu_share=0.0,
            port=PORT, log_verbosity=3,
            extra_args=list(bm.tensor_overrides(self.brain)) + list(extra))
        self.brain.apply_placement(cfg)
        self.engine.stop()
        time.sleep(1.5)
        t0 = time.time()
        sampler = bm.PeakSampler(self.telemetry).start()
        try:
            self.engine.start(cfg)
            self.engine.wait_ready(timeout=2400)
        except Exception as e:  # noqa: BLE001
            sampler.stop()
            log(f"LOAD FAILED {key}: {str(e)[:300]}")
            return {"ok": False, "ncmoe": 21, "error": str(e)[:500], "load_vram_gib": 0.0}
        sampler.stop()
        bm.wait_idle(BASE, timeout=240)
        time.sleep(2.0)
        got = bm.served_ctx(HOST, PORT)
        vram = sampler.vram_gib()
        info = {"ok": True, "ncmoe": 21, "load_vram_gib": round(vram, 3),
                "load_s": round(time.time() - t0, 1), "served_ctx": got, "args": cfg.to_args(engine_mod.model_path())}
        log(f"loaded {key} loadVRAM={vram:.2f} served={got} extra={extra}")
        if got and got < CTX:
            self.engine.stop()
            return {"ok": False, "ncmoe": 21, "error": f"n_ctx mismatch got {got}",
                    "load_vram_gib": round(vram, 3)}
        self.load_info = info
        return info

    def warm_full(self):
        self.brain.warm(1.0)
        t0 = time.time()
        while time.time() - t0 < 900:
            ws = getattr(self.brain, "warm_state", {}) or {}
            if not ws.get("active"):
                log(f"warm100 done rate={ws.get('rate_mbps')} MB/s")
                return
            time.sleep(3)
        log("warm100 TIMEOUT")

    def doc(self, kind, target, seed):
        ck = (kind, target, seed)
        if ck not in self.doc_cache:
            d, c = bm.build_document(BASE, target, seed=seed)
            q = {"retrieval": bm.RETRIEVAL_Q, "json": bm.JSON_Q, "prose": bm.PROSE_Q}[kind]
            self.doc_cache[ck] = (d + q, c)
        return self.doc_cache[ck]

    def measure_one(self, key, extra, passn, cell, kind, prompt, codes, npred, temp):
        tag = "-".join(extra).replace(" ", "_") if extra else "plain"
        run_key = f"{key} pass{passn} {cell} ctx={CTX} kv=q8_0/q8_0 ncmoe=21 ub=1024 bs=1 {tag}"
        if run_key in DONE:
            return None
        self.hb.set("titan-engine measure", run_key)
        tk, tp = (1, 1.0) if temp == 0.0 else (20, 0.95)
        m = bm.measure(BASE, self.telemetry, prompt, npred, False, temp, tk, tp)
        out = m.get("output") or ""
        found = len([c for c in codes if c in out]) if codes else None
        row = {"run_key": run_key, "config": key, "pass": passn, "cell": cell, "ts": time.time(),
               "ctx": CTX, "kv": "q8_0/q8_0", "mtp": "d3", "p_min": -1.0, "ncmoe": 21,
               "ubatch": 1024, "backend_sampling": True, "extra_args": list(extra),
               "workload": kind, "n_predict": npred,
               "prompt_tokens": m.get("prompt_tokens"), "output_tokens": m.get("output_tokens"),
               "pp_tps": m.get("prefill_tps"), "ttft_s": round((m.get("ttft_ms") or 0) / 1000.0, 2),
               "tg_tps": m.get("decode_tps"), "accept_pct": m.get("accept_pct"),
               "draft_n": m.get("draft_n"), "draft_accepted": m.get("draft_accepted"),
               "peak_vram_gib": m.get("peak_vram_gib"),
               "peak_vram_ded_gib": m.get("peak_vram_dedicated_gib"),
               "peak_ram_gib": m.get("peak_ram_gib"), "disk_mbps": m.get("peak_disk_mbps"),
               "pages_in_s": m.get("peak_pages_input"), "needle_found": found,
               "ok": bool(m.get("ok")), "error": m.get("error"), "load": self.load_info}
        save(row)
        log(f"ROW {key:<18} p{passn} {cell:<6} {kind:<9} pp={row['pp_tps']} tg={row['tg_tps']} "
            f"acc={row['accept_pct']} vramP={row['peak_vram_gib']} pages={row['pages_in_s']} needle={found}")
        return row

    def run_config(self, cfg):
        key, extra = cfg
        info = self.load(key, extra)
        cells = ("retrieval1", "retrieval2", "json1", "json2", "prose1", "prose2")
        if not info.get("ok"):
            for p in range(1, N + 1):
                for cell in cells:
                    k = f"{key} pass{p} {cell} loadfail"
                    if k not in DONE:
                        save({"run_key": k, "config": key, "pass": p, "cell": cell, "ts": time.time(),
                              "ctx": CTX, "kv": "q8_0/q8_0", "mtp": "d3", "ok": False,
                              "error": info.get("error"), "load": info})
            return
        self.warm_full()
        time.sleep(5)
        rp, rc = self.doc("retrieval", 8000 - 64 - 64, seed=1000 + CTX)
        jp, jc = self.doc("json", 2000 - 400 - 64, seed=2000 + CTX)
        pp_, pc = self.doc("prose", 2000 - 400 - 64, seed=2000 + CTX)
        for p in range(1, N + 1):
            self.measure_one(key, extra, p, "retrieval1", "retrieval", rp, rc, 64, 0.0)
            self.measure_one(key, extra, p, "retrieval2", "retrieval", rp, rc, 64, 0.0)
            self.measure_one(key, extra, p, "json1", "json", jp, jc, 400, 0.6)
            self.measure_one(key, extra, p, "json2", "json", jp, jc, 400, 0.6)
            self.measure_one(key, extra, p, "prose1", "prose", pp_, pc, 400, 0.6)
            self.measure_one(key, extra, p, "prose2", "prose", pp_, pc, 400, 0.6)

    def run(self):
        for cfg in CONFIGS:
            self.run_config(cfg)
        self.engine.stop()
        self.hb.set("titan-engine-done", "Phase 1 prototype finished")
        log("TITAN ENGINE PHASE1 DONE\n" + summary())
        return 0


def _stat(vals):
    v = sorted(float(x) for x in vals if x is not None)
    if not v:
        return (0.0, 0.0, 0.0)
    return (round(statistics.median(v), 2), round(min(v), 2), round(max(v), 2))


LOCKED = {"Q8BASE": {"mean_tg": 62.20, "r2pp": 308.55, "peakP": 13.70},
          "BASE32": {"mean_tg": 54.92, "r2pp": 300.61, "peakP": 13.50}}


def summary() -> str:
    rows = []
    for ln in open(JSONL, encoding="utf-8"):
        ln = ln.strip()
        if ln:
            rows.append(json.loads(ln))
    L = ["=== TITAN ENGINE PHASE 1 (32K gate, medians) ===",
         f"Locked refs: {LOCKED}"]
    med = {}
    for key, _extra in CONFIGS:
        cr = [r for r in rows if r.get("config") == key and r.get("ok")]
        med[key] = {}
        L.append(f"--- {key} runs={len(cr)} ---")
        for cell in ("retrieval1", "retrieval2", "json1", "json2", "prose1", "prose2"):
            x = [r for r in cr if r.get("cell") == cell]
            pp = _stat([r.get("pp_tps") for r in x]); tg = _stat([r.get("tg_tps") for r in x])
            ac = _stat([r.get("accept_pct") for r in x])
            med[key][cell] = {"pp": pp[0], "tg": tg[0], "acc": ac[0]}
            L.append(f"  {cell:<6} pp={pp[0]} [{pp[1]}..{pp[2]}]  tg={tg[0]} [{tg[1]}..{tg[2]}]  acc={ac[0]}")
        peakP = max((float(r.get("peak_vram_gib") or 0) for r in cr), default=0)
        peakD = max((float(r.get("peak_vram_ded_gib") or 0) for r in cr), default=0)
        med[key]["peakP"] = peakP; med[key]["peakD"] = peakD
        L.append(f"  peakVRAM proc={peakP:.2f} GiB  dedicated={peakD:.2f} GiB")

    def mean_tg(k):
        s = [float(med.get(k, {}).get(c, {}).get("tg") or 0) for c in ("retrieval2", "json1", "json2", "prose1", "prose2")]
        return sum(s) / len(s) if s else 0.0

    for key, _e in CONFIGS:
        mtg = mean_tg(key)
        r2pp = float(med.get(key, {}).get("retrieval2", {}).get("pp") or 0)
        peakP = float(med.get(key, {}).get("peakP") or 99)
        ok = mtg > LOCKED["Q8BASE"]["mean_tg"] and r2pp >= LOCKED["Q8BASE"]["r2pp"] and peakP <= 14.5
        L.append(f"{key}: mean-tg={mtg:.2f} r2pp={r2pp} peakP={peakP:.2f} -> {'PROMOTE-CANDIDATE' if ok else 'no-promote (research only)'}")
    out = "\n".join(L)
    with open(os.path.join(OUT, "titan_engine_summary.txt"), "w", encoding="utf-8") as fh:
        fh.write(out + "\n")
    return out


if __name__ == "__main__":
    sys.exit(S().run())
