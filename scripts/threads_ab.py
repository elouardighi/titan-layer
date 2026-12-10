"""3-pass thread check: CAND4 default -t 8 -tb 8 (CURRENT) vs -t 8 -tb 16 (TEST).

Both: ctx102400 q4_0 ncmoe22 MTP d3 ungated ub512 -bs, full warm, 3 passes x 6 cells.
Promote tb16 ONLY if median tg improves with zero pp/VRAM regression.
Resume-safe via threads_ab.jsonl.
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

OUT = os.path.join(ROOT, "data", "bench", "threads_ab")
os.makedirs(OUT, exist_ok=True)
JSONL = os.path.join(OUT, "threads_ab.jsonl")
LOG = os.path.join(OUT, "threads_ab.log")
HOST, PORT = "127.0.0.1", 1235
BASE = f"http://{HOST}:{PORT}"
CTX = 102400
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


CONFIGS = [
    ("CUR-t8tb8", 8, 8),
    ("TEST-t8tb16", 8, 16),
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

    def load(self, key, t, tb):
        bm.kill_port(PORT)
        engine_mod.kill_orphan_llama_servers(log=lambda n, d: log(f"orphan: {n} {d}"))
        self.hb.set("threads-ab load", f"{key} t={t} tb={tb}")
        extra = list(bm.tensor_overrides(self.brain)) + ["--backend-sampling"]
        cfg = engine_mod.ServerConfig(
            ctx_size=CTX, n_gpu_layers=99, n_cpu_moe=22,
            cache_type_k="q4_0", cache_type_v="q4_0", flash_attn=True,
            batch_size=2048, ubatch_size=512, threads=t, threads_batch=tb,
            parallel=1, spec_type="draft-mtp", spec_draft_n_max=3,
            spec_draft_p_min=-1.0, backend_sampling=True,
            port=PORT, log_verbosity=3, extra_args=extra)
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
            return {"ok": False, "error": str(e)[:500], "load_vram_gib": 0.0}
        sampler.stop()
        bm.wait_idle(BASE, timeout=240)
        time.sleep(2.0)
        got = bm.served_ctx(HOST, PORT)
        vram = sampler.vram_gib()
        info = {"ok": True, "load_vram_gib": round(vram, 3),
                "load_s": round(time.time() - t0, 1), "served_ctx": got}
        log(f"loaded {key} t={t} tb={tb} loadVRAM={vram:.2f} served={got}")
        if got and got < CTX:
            self.engine.stop()
            return {"ok": False, "error": f"n_ctx mismatch got {got}", "load_vram_gib": round(vram, 3)}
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

    def measure_one(self, key, t, tb, passn, cell, kind, prompt, codes, npred, temp):
        run_key = f"{key} pass{passn} {cell} t={t} tb={tb}"
        if run_key in DONE:
            return None
        self.hb.set("threads-ab measure", run_key)
        tk, tp = (1, 1.0) if temp == 0.0 else (20, 0.95)
        m = bm.measure(BASE, self.telemetry, prompt, npred, False, temp, tk, tp)
        out = m.get("output") or ""
        found = len([c for c in codes if c in out]) if codes else None
        row = {"run_key": run_key, "config": key, "pass": passn, "cell": cell, "ts": time.time(),
               "ctx": CTX, "kv": "q4_0", "mtp": "d3", "p_min": -1.0, "ncmoe": 22,
               "ubatch": 512, "backend_sampling": True, "threads": t, "threads_batch": tb,
               "workload": kind, "n_predict": npred,
               "prompt_tokens": m.get("prompt_tokens"), "output_tokens": m.get("output_tokens"),
               "pp_tps": m.get("prefill_tps"), "ttft_s": round((m.get("ttft_ms") or 0) / 1000.0, 2),
               "tg_tps": m.get("decode_tps"), "accept_pct": m.get("accept_pct"),
               "draft_n": m.get("draft_n"), "draft_accepted": m.get("draft_accepted"),
               "peak_vram_gib": m.get("peak_vram_gib"),
               "peak_vram_ded_gib": m.get("peak_vram_dedicated_gib"),
               "peak_ram_gib": m.get("peak_ram_gib"), "pages_in_s": m.get("peak_pages_input"),
               "needle_found": found, "ok": bool(m.get("ok")), "error": m.get("error"),
               "load": self.load_info}
        save(row)
        log(f"ROW {key:<12} p{passn} {cell:<6} {kind:<9} pp={row['pp_tps']} tg={row['tg_tps']} "
            f"acc={row['accept_pct']} vramP={row['peak_vram_gib']} pages={row['pages_in_s']} needle={found}")
        return row

    def run_config(self, key, t, tb):
        info = self.load(key, t, tb)
        if not info.get("ok"):
            for p in range(1, N + 1):
                for cell in ("retrieval1", "retrieval2", "json1", "json2", "prose1", "prose2"):
                    k = f"{key} pass{p} {cell} t={t} tb={tb}"
                    if k not in DONE:
                        save({"run_key": k, "config": key, "pass": p, "cell": cell, "ts": time.time(),
                              "ctx": CTX, "kv": "q4_0", "mtp": "d3", "p_min": -1.0, "ncmoe": 22,
                              "ubatch": 512, "backend_sampling": True, "threads": t,
                              "threads_batch": tb, "workload": "loadfail", "ok": False,
                              "error": info.get("error"), "load": info, "pp_tps": 0, "tg_tps": 0,
                              "ttft_s": 0, "peak_vram_gib": 0, "peak_vram_ded_gib": 0,
                              "peak_ram_gib": 0, "accept_pct": None, "needle_found": 0})
            return
        self.warm_full()
        time.sleep(5)
        rp, rc = self.doc("retrieval", 8000 - 64 - 64, seed=1000 + CTX)
        jp, jc = self.doc("json", 2000 - 400 - 64, seed=2000 + CTX)
        pp_, pc = self.doc("prose", 2000 - 400 - 64, seed=2000 + CTX)
        for p in range(1, N + 1):
            self.measure_one(key, t, tb, p, "retrieval1", "retrieval", rp, rc, 64, 0.0)
            self.measure_one(key, t, tb, p, "retrieval2", "retrieval", rp, rc, 64, 0.0)
            self.measure_one(key, t, tb, p, "json1", "json", jp, jc, 400, 0.6)
            self.measure_one(key, t, tb, p, "json2", "json", jp, jc, 400, 0.6)
            self.measure_one(key, t, tb, p, "prose1", "prose", pp_, pc, 400, 0.6)
            self.measure_one(key, t, tb, p, "prose2", "prose", pp_, pc, 400, 0.6)

    def run(self):
        for key, t, tb in CONFIGS:
            self.run_config(key, t, tb)
        self.engine.stop()
        self.hb.set("threads-ab-done", "threads A/B finished")
        log("THREADS AB DONE\n" + summary())
        return 0


def _stat(vals):
    v = sorted(float(x) for x in vals if x is not None)
    if not v:
        return (0.0, 0.0, 0.0)
    return (round(statistics.median(v), 2), round(min(v), 2), round(max(v), 2))


def summary() -> str:
    rows = []
    for ln in open(JSONL, encoding="utf-8"):
        ln = ln.strip()
        if ln:
            rows.append(json.loads(ln))
    L = ["=== THREADS A/B SUMMARY (median [min..max]) ==="]
    agg = {}
    for key, t, tb in CONFIGS:
        cr = [r for r in rows if r.get("config") == key and r.get("ok")]
        agg[key] = {}
        L.append(f"--- {key} (t={t} tb={tb}) runs={len(cr)} ---")
        for cell in ("retrieval1", "retrieval2", "json1", "json2", "prose1", "prose2"):
            x = [r for r in cr if r.get("cell") == cell]
            pp = _stat([r.get("pp_tps") for r in x]); tg = _stat([r.get("tg_tps") for r in x])
            ac = _stat([r.get("accept_pct") for r in x])
            agg[key][cell] = {"pp": pp[0], "tg": tg[0], "acc": ac[0]}
            L.append(f"  {cell:<6} pp={pp[0]} [{pp[1]}..{pp[2]}]  tg={tg[0]} [{tg[1]}..{tg[2]}]  acc={ac[0]}")
        peakP = max((float(r.get("peak_vram_gib") or 0) for r in cr), default=0)
        peakD = max((float(r.get("peak_vram_ded_gib") or 0) for r in cr), default=0)
        agg[key]["peakP"] = peakP; agg[key]["peakD"] = peakD
        L.append(f"  peakVRAM proc={peakP:.2f} GiB  dedicated={peakD:.2f} GiB")
    def mean_tg(k):
        s = [float(agg.get(k, {}).get(c, {}).get("tg") or 0) for c in ("retrieval2", "json1", "json2", "prose1", "prose2")]
        return sum(s) / len(s) if s else 0.0
    def med_pp(k, cell):
        return float(agg.get(k, {}).get(cell, {}).get("pp") or 0)
    cur_tg, tst_tg = mean_tg("CUR-t8tb8"), mean_tg("TEST-t8tb16")
    pp_ok = all(med_pp("TEST-t8tb16", c) >= med_pp("CUR-t8tb8", c) - 1e-9
                for c in ("retrieval1", "retrieval2", "json1", "json2", "prose1", "prose2"))
    vram_ok = (agg.get("TEST-t8tb16", {}).get("peakP", 99) <= agg.get("CUR-t8tb8", {}).get("peakP", 0) + 0.02
               and agg.get("TEST-t8tb16", {}).get("peakD", 99) <= agg.get("CUR-t8tb8", {}).get("peakD", 0) + 0.05)
    promote = tst_tg > cur_tg and pp_ok and vram_ok
    L.append(f"CUR mean-tg={cur_tg:.2f}  TEST mean-tg={tst_tg:.2f}  delta={tst_tg-cur_tg:+.2f}  "
             f"pp_no_regression={pp_ok}  vram_no_regression={vram_ok}  => "
             f"{'PROMOTE -t 8 -tb 16' if promote else 'KEEP -t 8 -tb 8'}")
    out = "\n".join(L)
    with open(os.path.join(OUT, "threads_ab_summary.txt"), "w", encoding="utf-8") as fh:
        fh.write(out + "\n")
    return out


if __name__ == "__main__":
    sys.exit(S().run())
