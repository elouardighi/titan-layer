"""Focused tests requested from Reddit replies:

A) F16 KV on UD-Q4_K_M (16GB RAM box): ctx 51200/102400, K+V f16 at ncmoe 24/26/28,
   plus asymmetric K=f16/V=q8_0 at 102400 ncmoe24. MTP d3 ungated, ub512, -bs, t8/tb8.
B) ubatch 1024 at 256k: ctx256000 q4_0 ncmoe26 MTP off, ub512 (control) vs ub1024,
   full warm; B1 also gets one 64k-prompt retrieval cell as extended stability check.

Every config: fresh load + full 100% expert warm, then suite cells.
Resume-safe via f16_ub256.jsonl.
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

OUT = os.path.join(ROOT, "data", "bench", "f16_ub256")
os.makedirs(OUT, exist_ok=True)
JSONL = os.path.join(OUT, "f16_ub256.jsonl")
LOG = os.path.join(OUT, "f16_ub256.log")
HOST, PORT = "127.0.0.1", 1235
BASE = f"http://{HOST}:{PORT}"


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


# key, ctx, kvK, kvV, ncmoe, mtp_label, spec, dn, ub, kind("std"|"long"|"long64")
CONFIGS = [
    ("A1-f16-51k-n24", 51200, "f16", "f16", 24, "d3", "draft-mtp", 3, 512, "std"),
    ("A2-f16-51k-n26", 51200, "f16", "f16", 26, "d3", "draft-mtp", 3, 512, "std"),
    ("A3-f16-102k-n26", 102400, "f16", "f16", 26, "d3", "draft-mtp", 3, 512, "std"),
    ("A4-f16-102k-n28", 102400, "f16", "f16", 28, "d3", "draft-mtp", 3, 512, "std"),
    ("A5-Kf16Vq8-102k-n24", 102400, "f16", "q8_0", 24, "d3", "draft-mtp", 3, 512, "std"),
    ("B0-256k-ub512", 256000, "q4_0", "q4_0", 26, "off", "", 0, 512, "long"),
    ("B1-256k-ub1024", 256000, "q4_0", "q4_0", 26, "off", "", 0, 1024, "long64"),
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

    def load(self, key, ctx, kvk, kvv, ncmoe, spec, dn, ub):
        bm.kill_port(PORT)
        engine_mod.kill_orphan_llama_servers(log=lambda n, d: log(f"orphan: {n} {d}"))
        self.hb.set("f16ub load", f"{key} ctx={ctx} kv={kvk}/{kvv} ncmoe={ncmoe} ub={ub}")
        cfg = engine_mod.ServerConfig(
            ctx_size=ctx, n_gpu_layers=99, n_cpu_moe=ncmoe,
            cache_type_k=kvk, cache_type_v=kvv, flash_attn=True,
            batch_size=2048, ubatch_size=ub, threads=8, threads_batch=8,
            parallel=1, spec_type=spec, spec_draft_n_max=dn,
            spec_draft_p_min=-1.0, backend_sampling=True,
            port=PORT, log_verbosity=3, extra_args=bm.tensor_overrides(self.brain))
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
        log(f"loaded {key} ctx={ctx} kv={kvk}/{kvv} ncmoe={ncmoe} ub={ub} "
            f"loadVRAM={vram:.2f} served={got}")
        if got and got < ctx:
            self.engine.stop()
            return {"ok": False, "ncmoe": ncmoe, "error": f"n_ctx mismatch got {got}",
                    "load_vram_gib": round(vram, 3)}
        self.load_info = info
        return info

    def warm_full(self):
        w = self.brain.warm(1.0)
        t0 = time.time()
        while time.time() - t0 < 1500:
            ws = getattr(self.brain, "warm_state", {}) or {}
            if not ws.get("active"):
                log(f"warm100 done bytes={ws.get('bytes')} rate={ws.get('rate_mbps')} MB/s")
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

    def measure_one(self, cfgkey, ctx, kvk, kvv, ncmoe, mtplabel, ub, cell, kind, prompt, codes, npred, temp):
        run_key = (f"{cfgkey} {cell} ctx={ctx} kv={kvk}/{kvv} mtp={mtplabel} "
                   f"ncmoe={ncmoe} ub={ub}")
        if run_key in DONE:
            log(f"skip {run_key}")
            return None
        self.hb.set("f16ub measure", run_key)
        tk, tp = (1, 1.0) if temp == 0.0 else (20, 0.95)
        m = bm.measure(BASE, self.telemetry, prompt, npred, False, temp, tk, tp)
        out = m.get("output") or ""
        found = len([c for c in codes if c in out]) if codes else None
        row = {"run_key": run_key, "config": cfgkey, "cell": cell, "ts": time.time(),
               "ctx": ctx, "kv": f"{kvk}/{kvv}", "mtp": mtplabel, "p_min": -1.0,
               "ncmoe": ncmoe, "ubatch": ub, "backend_sampling": True,
               "workload": kind, "n_predict": npred,
               "prompt_tokens": m.get("prompt_tokens"), "output_tokens": m.get("output_tokens"),
               "pp_tps": m.get("prefill_tps"), "ttft_s": round((m.get("ttft_ms") or 0) / 1000.0, 2),
               "tg_tps": m.get("decode_tps"), "accept_pct": m.get("accept_pct"),
               "draft_n": m.get("draft_n"), "draft_accepted": m.get("draft_accepted"),
               "peak_vram_gib": m.get("peak_vram_gib"),
               "peak_vram_ded_gib": m.get("peak_vram_dedicated_gib"),
               "peak_ram_gib": m.get("peak_ram_gib"), "disk_mbps": m.get("peak_disk_mbps"),
               "pages_in_s": m.get("peak_pages_input"),
               "needle_found": found, "ok": bool(m.get("ok")), "error": m.get("error"),
               "load": self.load_info}
        save(row)
        log(f"ROW {cfgkey:<22} {cell:<6} {kind:<9} pp={row['pp_tps']} tg={row['tg_tps']} "
            f"acc={row['accept_pct']} vramP={row['peak_vram_gib']} vramD={row['peak_vram_ded_gib']} "
            f"pages={row['pages_in_s']} needle={found}")
        return row

    def cells_for(self, kind):
        if kind == "std":
            rp, rc = self.doc("retrieval", 8000 - 64 - 64, seed=1000)
            jp, jc = self.doc("json", 2000 - 400 - 64, seed=2000)
            pp_, pc = self.doc("prose", 2000 - 400 - 64, seed=2000)
            return [
                ("retrieval1", "retrieval", rp, rc, 64, 0.0),
                ("retrieval2", "retrieval", rp, rc, 64, 0.0),
                ("json1", "json", jp, jc, 400, 0.6),
                ("json2", "json", jp, jc, 400, 0.6),
                ("prose1", "prose", pp_, pc, 400, 0.6),
                ("prose2", "prose", pp_, pc, 400, 0.6),
            ]
        # long / long64: 16k retrieval prompt at 256k ctx (+ optional 64k cell)
        rp, rc = self.doc("retrieval", 16384 - 64 - 64, seed=1000)
        jp, jc = self.doc("json", 2000 - 400 - 64, seed=2000)
        pp_, pc = self.doc("prose", 2000 - 400 - 64, seed=2000)
        cells = [
            ("retrieval1", "retrieval", rp, rc, 64, 0.0),
            ("retrieval2", "retrieval", rp, rc, 64, 0.0),
            ("json1", "json", jp, jc, 400, 0.6),
            ("prose1", "prose", pp_, pc, 400, 0.6),
        ]
        if kind == "long64":
            bp, bc = self.doc("retrieval", 65536 - 64 - 64, seed=1000)
            cells.append(("retrieval64k", "retrieval", bp, bc, 64, 0.0))
        return cells

    def run_config(self, cfg):
        key, ctx, kvk, kvv, ncmoe, mtplabel, spec, dn, ub, kind = cfg
        info = self.load(key, ctx, kvk, kvv, ncmoe, spec, dn, ub)
        cells = self.cells_for(kind)
        if not info.get("ok"):
            for cell, wl, _p, _c, npred, _t in cells:
                k = (f"{key} {cell} ctx={ctx} kv={kvk}/{kvv} mtp={mtplabel} "
                     f"ncmoe={ncmoe} ub={ub}")
                if k not in DONE:
                    save({"run_key": k, "config": key, "cell": cell, "ts": time.time(),
                          "ctx": ctx, "kv": f"{kvk}/{kvv}", "mtp": mtplabel, "p_min": -1.0,
                          "ncmoe": ncmoe, "ubatch": ub, "backend_sampling": True,
                          "workload": wl, "n_predict": npred, "ok": False,
                          "error": info.get("error"), "load": info, "pp_tps": 0, "tg_tps": 0,
                          "ttft_s": 0, "peak_vram_gib": 0, "peak_vram_ded_gib": 0,
                          "peak_ram_gib": 0, "accept_pct": None, "needle_found": 0})
            return
        self.warm_full()
        time.sleep(5)
        for cell, wl, prompt, codes, npred, temp in cells:
            self.measure_one(key, ctx, kvk, kvv, ncmoe, mtplabel, ub,
                             cell, wl, prompt, codes, npred, temp)

    def run(self):
        for cfg in CONFIGS:
            self.run_config(cfg)
        self.engine.stop()
        self.hb.set("f16ub-done", "F16 + ub256k tests finished")
        log("F16UB DONE\n" + summary())
        return 0


def _med(vals):
    v = sorted(float(x) for x in vals if x is not None)
    return round(statistics.median(v), 2) if v else 0.0


def summary() -> str:
    rows = []
    for ln in open(JSONL, encoding="utf-8"):
        ln = ln.strip()
        if ln:
            rows.append(json.loads(ln))
    L = ["=== F16 KV + ub1024@256k SUMMARY ==="]
    for cfg in CONFIGS:
        key = cfg[0]
        cr = [r for r in rows if r.get("config") == key and r.get("ok")]
        def med(cell, field):
            return _med([r.get(field) for r in cr if r.get("cell") == cell])
        peakP = max((float(r.get("peak_vram_gib") or 0) for r in cr), default=0)
        peakD = max((float(r.get("peak_vram_ded_gib") or 0) for r in cr), default=0)
        r2pp, r2tg = med("retrieval2", "pp_tps"), med("retrieval2", "tg_tps")
        jtg = _med([r.get("tg_tps") for r in cr if r.get("cell") in ("json1", "json2")])
        ptg = _med([r.get("tg_tps") for r in cr if r.get("cell") in ("prose1", "prose2")])
        ndl = max((int(r.get("needle_found") or 0) for r in cr if r.get("cell", "").startswith("retrieval")), default=0)
        L.append(f"{key:<22} r2pp={r2pp} r2tg={r2tg} json-tg={jtg} prose-tg={ptg} "
                 f"peakP={peakP:.2f} peakD={peakD:.2f} needle={ndl}/3 runs={len(cr)}")
    out = "\n".join(L)
    with open(os.path.join(OUT, "f16_ub256_summary.txt"), "w", encoding="utf-8") as fh:
        fh.write(out + "\n")
    return out


if __name__ == "__main__":
    sys.exit(S().run())
