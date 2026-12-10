"""N=3 verification for CANDIDATE-3 (nc23/d3/ub1024/-bs) and CANDIDATE-4 (nc22/d3/ub512/-bs).

BASE medians are locked from verify3 (nc22/d3/ub512): r2 pp 298.06, mean-tg 52.33,
proc 13.83, dedicated 14.82. Full warm per config, 3 passes x 6 cells.
Resume-safe via verify34.jsonl.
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

OUT = os.path.join(ROOT, "data", "bench", "verify34")
os.makedirs(OUT, exist_ok=True)
JSONL = os.path.join(OUT, "verify34.jsonl")
LOG = os.path.join(OUT, "verify34.log")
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
    ("CAND3-n23ub1024bs", 23, 3, 1024, True),
    ("CAND4-n22ub512bs", 22, 3, 512, True),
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

    def load(self, key, ncmoe, dmax, ub, bs):
        bm.kill_port(PORT)
        engine_mod.kill_orphan_llama_servers(log=lambda n, d: log(f"orphan: {n} {d}"))
        self.hb.set("verify34 load", f"{key} ncmoe={ncmoe} ub={ub} bs={bs}")
        extra = list(bm.tensor_overrides(self.brain))
        if bs:
            extra += ["--backend-sampling"]
        cfg = engine_mod.ServerConfig(
            ctx_size=CTX, n_gpu_layers=99, n_cpu_moe=ncmoe,
            cache_type_k="q4_0", cache_type_v="q4_0", flash_attn=True,
            batch_size=2048, ubatch_size=ub, threads=8, threads_batch=8,
            parallel=1, spec_type="draft-mtp", spec_draft_n_max=dmax,
            spec_draft_p_min=-1.0, port=PORT, log_verbosity=3, extra_args=extra)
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
            return {"ok": False, "ncmoe": ncmoe, "error": str(e)[:500], "load_vram_gib": 0.0}
        sampler.stop()
        bm.wait_idle(BASE, timeout=240)
        time.sleep(2.0)
        got = bm.served_ctx(HOST, PORT)
        vram = sampler.vram_gib()
        info = {"ok": True, "ncmoe": ncmoe, "load_vram_gib": round(vram, 3),
                "load_s": round(time.time() - t0, 1), "served_ctx": got}
        log(f"loaded {key} ncmoe={ncmoe} ub={ub} bs={bs} loadVRAM={vram:.2f} served={got}")
        if got and got < CTX:
            self.engine.stop()
            return {"ok": False, "ncmoe": ncmoe, "error": f"n_ctx mismatch got {got}",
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

    def measure_one(self, key, ncmoe, ub, bs, passn, cell, kind, prompt, codes, npred, temp):
        run_key = f"{key} pass{passn} {cell} ncmoe={ncmoe} ub={ub} bs={int(bs)}"
        if run_key in DONE:
            return None
        self.hb.set("verify34 measure", run_key)
        tk, tp = (1, 1.0) if temp == 0.0 else (20, 0.95)
        m = bm.measure(BASE, self.telemetry, prompt, npred, False, temp, tk, tp)
        out = m.get("output") or ""
        found = len([c for c in codes if c in out]) if codes else None
        row = {"run_key": run_key, "config": key, "pass": passn, "cell": cell, "ts": time.time(),
               "ctx": CTX, "kv": "q4_0", "mtp": "d3", "p_min": -1.0, "ncmoe": ncmoe,
               "ubatch": ub, "backend_sampling": bool(bs), "workload": kind, "n_predict": npred,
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
            f"acc={row['accept_pct']} vramP={row['peak_vram_gib']} vramD={row['peak_vram_ded_gib']} "
            f"pages={row['pages_in_s']} needle={found}")
        return row

    def run_config(self, key, ncmoe, dmax, ub, bs):
        info = self.load(key, ncmoe, dmax, ub, bs)
        if not info.get("ok"):
            for p in range(1, N + 1):
                for cell in ("retrieval1", "retrieval2", "json1", "json2", "prose1", "prose2"):
                    k = f"{key} pass{p} {cell} ncmoe={ncmoe} ub={ub} bs={int(bs)}"
                    if k not in DONE:
                        save({"run_key": k, "config": key, "pass": p, "cell": cell, "ts": time.time(),
                              "ctx": CTX, "kv": "q4_0", "mtp": "d3", "p_min": -1.0, "ncmoe": ncmoe,
                              "ubatch": ub, "backend_sampling": bool(bs), "workload": "loadfail",
                              "ok": False, "error": info.get("error"), "load": info,
                              "pp_tps": 0, "tg_tps": 0, "ttft_s": 0, "peak_vram_gib": 0,
                              "peak_vram_ded_gib": 0, "peak_ram_gib": 0, "accept_pct": None,
                              "needle_found": 0})
            return
        self.warm_full()
        time.sleep(5)
        rp, rc = self.doc("retrieval", 8000 - 64 - 64, seed=1000 + CTX)
        jp, jc = self.doc("json", 2000 - 400 - 64, seed=2000 + CTX)
        pp_, pc = self.doc("prose", 2000 - 400 - 64, seed=2000 + CTX)
        for p in range(1, N + 1):
            self.measure_one(key, ncmoe, ub, bs, p, "retrieval1", "retrieval", rp, rc, 64, 0.0)
            self.measure_one(key, ncmoe, ub, bs, p, "retrieval2", "retrieval", rp, rc, 64, 0.0)
            self.measure_one(key, ncmoe, ub, bs, p, "json1", "json", jp, jc, 400, 0.6)
            self.measure_one(key, ncmoe, ub, bs, p, "json2", "json", jp, jc, 400, 0.6)
            self.measure_one(key, ncmoe, ub, bs, p, "prose1", "prose", pp_, pc, 400, 0.6)
            self.measure_one(key, ncmoe, ub, bs, p, "prose2", "prose", pp_, pc, 400, 0.6)

    def run(self):
        for key, nc, dm, ub, bs in CONFIGS:
            self.run_config(key, nc, dm, ub, bs)
        self.engine.stop()
        self.hb.set("verify34-done", "CAND3/4 verification finished")
        log("VERIFY34 DONE\n" + summary())
        return 0


def _stat(vals):
    v = sorted(float(x) for x in vals if x is not None)
    if not v:
        return (0.0, 0.0, 0.0)
    return (round(statistics.median(v), 2), round(min(v), 2), round(max(v), 2))


BASE_MED = {"retrieval2_pp": 298.06, "mean_tg": 52.33, "peakP": 13.83, "peakD": 14.82}


def summary() -> str:
    rows = []
    for ln in open(JSONL, encoding="utf-8"):
        ln = ln.strip()
        if ln:
            rows.append(json.loads(ln))
    L = ["=== CAND3/CAND4 N=3 SUMMARY (vs locked BASE) ===",
         f"BASE locked: r2pp={BASE_MED['retrieval2_pp']} mean-tg={BASE_MED['mean_tg']} "
         f"peakP={BASE_MED['peakP']} peakD={BASE_MED['peakD']}"]
    med = {}
    for key, nc, dm, ub, bs in CONFIGS:
        cr = [r for r in rows if r.get("config") == key and r.get("ok")]
        med[key] = {}
        L.append(f"--- {key} (ncmoe={nc} d{dm} ub={ub} bs={bs}) runs={len(cr)} ---")
        for cell in ("retrieval1", "retrieval2", "json1", "json2", "prose1", "prose2"):
            x = [r for r in cr if r.get("cell") == cell]
            pp = _stat([r.get("pp_tps") for r in x]); tg = _stat([r.get("tg_tps") for r in x])
            ac = _stat([r.get("accept_pct") for r in x]); tt = _stat([r.get("ttft_s") for r in x])
            med[key][cell] = {"pp": pp[0], "tg": tg[0], "acc": ac[0]}
            L.append(f"  {cell:<6} pp={pp[0]} [{pp[1]}..{pp[2]}]  tg={tg[0]} [{tg[1]}..{tg[2]}]  "
                     f"acc={ac[0]} [{ac[1]}..{ac[2]}]  ttft={tt[0]}s")
        peakP = max((float(r.get("peak_vram_gib") or 0) for r in cr), default=0)
        peakD = max((float(r.get("peak_vram_ded_gib") or 0) for r in cr), default=0)
        L.append(f"  peakVRAM proc={peakP:.2f} GiB  dedicated={peakD:.2f} GiB")
    def mean_tg(k):
        s = [float(med.get(k, {}).get(c, {}).get("tg") or 0) for c in ("retrieval2", "json1", "json2", "prose1", "prose2")]
        return sum(s) / len(s) if s else 0.0
    for key, nc, dm, ub, bs in CONFIGS:
        cr = [r for r in rows if r.get("config") == key and r.get("ok")]
        peakP = max((float(r.get("peak_vram_gib") or 0) for r in cr), default=99)
        peakD = max((float(r.get("peak_vram_ded_gib") or 0) for r in cr), default=99)
        r2pp = float(med.get(key, {}).get("retrieval2", {}).get("pp") or 0)
        mtg = mean_tg(key)
        vram_ok = peakP <= 13.90 and peakD <= 14.85
        if key.startswith("CAND3"):
            ok = vram_ok and r2pp >= 460 and mtg >= 55.0
            gate = f"VRAM {'OK' if vram_ok else 'FAIL'}  r2pp>=460 {'OK' if r2pp>=460 else 'FAIL'}  mean-tg>=55 {'OK' if mtg>=55.0 else 'FAIL'}"
        else:
            ok = vram_ok and mtg >= 55.0 and r2pp >= 290
            gate = f"VRAM {'OK' if vram_ok else 'FAIL'}  mean-tg>=55 {'OK' if mtg>=55.0 else 'FAIL'}  r2pp>=290 {'OK' if r2pp>=290 else 'FAIL'}"
        L.append(f"{key}: peakP={peakP:.2f} peakD={peakD:.2f} r2pp_med={r2pp} mean-tg={mtg:.2f} -> {gate} => {'PROMOTE' if ok else 'keep'}")
    out = "\n".join(L)
    with open(os.path.join(OUT, "verify34_summary.txt"), "w", encoding="utf-8") as fh:
        fh.write(out + "\n")
    return out


if __name__ == "__main__":
    sys.exit(S().run())
