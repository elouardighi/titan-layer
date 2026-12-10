"""A/B/C optimization sweep for the Qwen4 102400/q4_0 default profile.

Variants (all ctx=102400 kv=q4_0, fa on, parallel 1, lazy on, cache_ram 0,
per_layer table on CPU, full 100% warm before measuring):
  BASE  ncmoe22 d3 ungated ub512      (current default, re-measured as control)
  A     ncmoe22 d2 (nmax2 nmin1) ub512
  B1    ncmoe23 d3 ub512
  B2    ncmoe23 d2 ub512
  C     ncmoe23 d3 ub1024             (vocab flag unsupported in b13016 -> skipped)
Each variant runs the exact 6-prompt suite: retrieval x2 (8k/64), json x2, prose x2 (2k/400).
Resume-safe via ab_sweep.jsonl. Promotion rule applied in summary().
"""
from __future__ import annotations

import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import bench_matrix as bm  # noqa: E402
from titan_layer import engine as engine_mod, hardware  # noqa: E402
from titan_layer.brain import Brain  # noqa: E402

OUT = os.path.join(ROOT, "data", "bench", "ab_sweep")
os.makedirs(OUT, exist_ok=True)
JSONL = os.path.join(OUT, "ab_sweep.jsonl")
LOG = os.path.join(OUT, "ab_sweep.log")
HOST, PORT = "127.0.0.1", 1235
BASE = f"http://{HOST}:{PORT}"
CTX = 102400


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


VARIANTS = [
    # key, ncmoe, draft_max, draft_min, ubatch
    ("BASE", 22, 3, 0, 512),
    ("A-d2", 22, 2, 1, 512),
    ("B1-n23d3", 23, 3, 0, 512),
    ("B2-n23d2", 23, 2, 1, 512),
    ("C-n23d3ub1024", 23, 3, 0, 1024),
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

    def load(self, vkey, ncmoe, dmax, dmin, ub):
        bm.kill_port(PORT)
        engine_mod.kill_orphan_llama_servers(log=lambda n, d: log(f"orphan: {n} {d}"))
        self.hb.set("ab-sweep load", f"{vkey} ncmoe={ncmoe} d{dmax} ub={ub}")
        cfg = engine_mod.ServerConfig(
            ctx_size=CTX, n_gpu_layers=99, n_cpu_moe=ncmoe,
            cache_type_k="q4_0", cache_type_v="q4_0", flash_attn=True,
            batch_size=2048, ubatch_size=ub, threads=8, threads_batch=8,
            parallel=1, spec_type="draft-mtp", spec_draft_n_max=dmax,
            spec_draft_n_min=dmin, spec_draft_p_min=-1.0, port=PORT, log_verbosity=3,
            extra_args=bm.tensor_overrides(self.brain))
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
            log(f"LOAD FAILED {vkey}: {str(e)[:300]}")
            return {"ok": False, "ncmoe": ncmoe, "error": str(e)[:500], "load_vram_gib": 0.0}
        sampler.stop()
        bm.wait_idle(BASE, timeout=240)
        time.sleep(2.0)
        got = bm.served_ctx(HOST, PORT)
        vram = sampler.vram_gib()
        info = {"ok": True, "ncmoe": ncmoe, "load_vram_gib": round(vram, 3),
                "load_s": round(time.time() - t0, 1), "served_ctx": got}
        log(f"loaded {vkey} ncmoe={ncmoe} d{dmax} ub={ub} loadVRAM={vram:.2f} served={got}")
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
                log(f"warm100 done bytes={ws.get('bytes')} rate={ws.get('rate_mbps')} MB/s")
                return ws
            time.sleep(3)
        log("warm100 TIMEOUT")
        return {}

    def doc(self, kind, target, seed):
        ck = (kind, target, seed)
        if ck not in self.doc_cache:
            d, c = bm.build_document(BASE, target, seed=seed)
            q = {"retrieval": bm.RETRIEVAL_Q, "json": bm.JSON_Q, "prose": bm.PROSE_Q}[kind]
            self.doc_cache[ck] = (d + q, c)
        return self.doc_cache[ck]

    def measure_one(self, vkey, ncmoe, dmax, dmin, ub, cell, kind, prompt, codes, npred, temp):
        run_key = f"{vkey} ctx={CTX} kv=q4_0 mtp=d{dmax} pmin=-1.0 ncmoe={ncmoe} ub={ub} {cell} {kind}"
        if run_key in DONE:
            log(f"skip {run_key}")
            return None
        self.hb.set("ab-sweep measure", run_key)
        tk, tp = (1, 1.0) if temp == 0.0 else (20, 0.95)
        m = bm.measure(BASE, self.telemetry, prompt, npred, False, temp, tk, tp)
        out = m.get("output") or ""
        found = len([c for c in codes if c in out]) if codes else None
        row = {"run_key": run_key, "variant": vkey, "cell": cell, "ts": time.time(),
               "ctx": CTX, "kv": "q4_0", "mtp": f"d{dmax}", "p_min": -1.0, "ncmoe": ncmoe,
               "ubatch": ub, "workload": kind, "n_predict": npred,
               "prompt_tokens": m.get("prompt_tokens"), "output_tokens": m.get("output_tokens"),
               "pp_tps": m.get("prefill_tps"), "ttft_s": round((m.get("ttft_ms") or 0) / 1000.0, 2),
               "tg_tps": m.get("decode_tps"), "accept_pct": m.get("accept_pct"),
               "draft_n": m.get("draft_n"), "draft_accepted": m.get("draft_accepted"),
               "peak_vram_gib": m.get("peak_vram_gib"), "peak_ram_gib": m.get("peak_ram_gib"),
               "disk_mbps": m.get("peak_disk_mbps"), "pages_in_s": m.get("peak_pages_input"),
               "needle_found": found, "error": m.get("error"), "load": self.load_info,
               "ok": bool(m.get("ok"))}
        save(row)
        log(f"ROW {vkey:<14} {cell:<6} {kind:<9} ncmoe={ncmoe} d{dmax} ub={ub} "
            f"pp={row['pp_tps']} tg={row['tg_tps']} acc={row['accept_pct']} "
            f"vram={row['peak_vram_gib']} pages={row['pages_in_s']} needle={found}")
        return row

    def run_variant(self, vkey, ncmoe, dmax, dmin, ub):
        info = self.load(vkey, ncmoe, dmax, dmin, ub)
        if not info.get("ok"):
            for cell in ("retrieval1", "retrieval2", "json1", "json2", "prose1", "prose2"):
                k = f"{vkey} ctx={CTX} kv=q4_0 mtp=d{dmax} pmin=-1.0 ncmoe={ncmoe} ub={ub} {cell} x"
                if k not in DONE:
                    save({"run_key": k, "variant": vkey, "cell": cell, "ts": time.time(),
                          "ctx": CTX, "kv": "q4_0", "mtp": f"d{dmax}", "p_min": -1.0,
                          "ncmoe": ncmoe, "ubatch": ub, "workload": "loadfail", "ok": False,
                          "error": info.get("error"), "load": info, "pp_tps": 0, "tg_tps": 0,
                          "ttft_s": 0, "peak_vram_gib": 0, "peak_ram_gib": 0, "accept_pct": None,
                          "needle_found": 0})
            return
        self.warm_full()
        time.sleep(5)  # let the page cache settle after the sequential warm read
        rp, rc = self.doc("retrieval", 8000 - 64 - 64, seed=1000 + CTX)
        self.measure_one(vkey, ncmoe, dmax, dmin, ub, "retrieval1", "retrieval", rp, rc, 64, 0.0)
        self.measure_one(vkey, ncmoe, dmax, dmin, ub, "retrieval2", "retrieval", rp, rc, 64, 0.0)
        jp, jc = self.doc("json", 2000 - 400 - 64, seed=2000 + CTX)
        self.measure_one(vkey, ncmoe, dmax, dmin, ub, "json1", "json", jp, jc, 400, 0.6)
        self.measure_one(vkey, ncmoe, dmax, dmin, ub, "json2", "json", jp, jc, 400, 0.6)
        pp_, pc = self.doc("prose", 2000 - 400 - 64, seed=2000 + CTX)
        self.measure_one(vkey, ncmoe, dmax, dmin, ub, "prose1", "prose", pp_, pc, 400, 0.6)
        self.measure_one(vkey, ncmoe, dmax, dmin, ub, "prose2", "prose", pp_, pc, 400, 0.6)

    def run(self):
        for vkey, nc, dm, dn, ub in VARIANTS:
            self.run_variant(vkey, nc, dm, dn, ub)
        self.engine.stop()
        self.hb.set("ab-sweep-done", "A/B/C sweep finished")
        s = summary()
        log("AB SWEEP DONE\n" + s)
        return 0


def summary() -> str:
    rows = []
    for ln in open(JSONL, encoding="utf-8"):
        ln = ln.strip()
        if ln:
            rows.append(json.loads(ln))
    L = ["=== A/B/C SWEEP SUMMARY ==="]
    variants = []
    for r in rows:
        if r.get("variant") not in variants:
            variants.append(r.get("variant"))
    table = []
    for v in variants:
        vr = [r for r in rows if r.get("variant") == v and r.get("ok")]
        def cell(c):
            cs = [r for r in vr if r.get("cell") == c]
            return cs[0] if cs else None
        r2, j1, j2 = cell("retrieval2"), cell("json1"), cell("json2")
        p1, p2 = cell("prose1"), cell("prose2")
        peak = max((float(r.get("peak_vram_gib") or 0) for r in vr), default=0)
        def f(r, k):
            return r.get(k) if r else None
        table.append((v, vr[0] if vr else {}, cell("retrieval2"), peak))
        L.append(f"{v}: ncmoe={f(vr[0] if vr else {},'ncmoe')} mtp={f(vr[0] if vr else {},'mtp')} ub={f(vr[0] if vr else {},'ubatch')} "
                 f"| r1 pp={f(cell('retrieval1'),'pp_tps')} tg={f(cell('retrieval1'),'tg_tps')} "
                 f"| r2 pp={f(cell('retrieval2'),'pp_tps')} tg={f(cell('retrieval2'),'tg_tps')} "
                 f"| json tg={f(j1,'tg_tps')}/{f(j2,'tg_tps')} acc={f(j1,'accept_pct')}/{f(j2,'accept_pct')} "
                 f"| prose tg={f(p1,'tg_tps')}/{f(p2,'tg_tps')} acc={f(p1,'accept_pct')}/{f(p2,'accept_pct')} "
                 f"| peakVRAM={peak}")
    def passes(v):
        vr = [r for r in rows if r.get("variant") == v and r.get("ok")]
        if not vr:
            return False
        def c(cell, k):
            x = [r for r in vr if r.get("cell") == cell]
            return float(x[0].get(k) or 0) if x else 0.0
        peak = max((float(r.get("peak_vram_gib") or 0) for r in vr), default=99)
        return (peak <= 14.50 and c("retrieval2", "pp_tps") >= 285 and c("retrieval2", "tg_tps") >= 58
                and c("json1", "tg_tps") >= 60 and c("json2", "tg_tps") >= 60
                and c("prose1", "tg_tps") >= 60 and c("prose2", "tg_tps") >= 60)
    winners = [v for v in variants if v != "BASE" and passes(v)]
    L.append(f"PROMOTION RULE (VRAM<=14.50, r2 pp>=285 tg>=58, json/prose tg>=60): winners={winners if winners else 'NONE - keep BASE ncmoe22/d3'}")
    out = "\n".join(L)
    with open(os.path.join(OUT, "ab_sweep_summary.txt"), "w", encoding="utf-8") as fh:
        fh.write(out + "\n")
    return out


if __name__ == "__main__":
    sys.exit(S().run())
