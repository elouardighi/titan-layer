"""256K hunt probes (Phase 2K): ctx256000 q4_0, full warm, probe cells.
Configs: nc24/ub1024/off, nc24/ub1024/d3, nc22/ub1024/d3, nc26/ub2048/off.
Cells per pass: retrieval1, retrieval2 (8k/64 t0), json1, prose1 (2k/400 t0.6). N=2.
Writes phase2k/results/suite256.jsonl (resume-safe). Port 1235 (caller stops gateway engine first).
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import bench_matrix as bm  # noqa: E402
from titan_layer import engine as engine_mod, hardware  # noqa: E402
from titan_layer.brain import Brain  # noqa: E402

OUT = os.path.join(ROOT, "phase2k", "results")
os.makedirs(OUT, exist_ok=True)
JSONL = os.path.join(OUT, "suite256.jsonl")
LOG = os.path.join(ROOT, "phase2k", "LOG.md")
HOST, PORT = "127.0.0.1", 1235
BASE = f"http://{HOST}:{PORT}"
CTX = 256000
N = 2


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
            except Exception:
                pass


def save(row: dict) -> None:
    with open(JSONL, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, default=str) + "\n")
        f.flush()
    DONE.add(row["run_key"])


# key, ncmoe, ubatch, batch, dmax (0=off)
CONFIGS = [
    ("P1-nc24-ub1024-off", 24, 1024, 2048, 0),
    ("P2-nc24-ub1024-d3", 24, 1024, 2048, 3),
    ("P3-nc22-ub1024-d3", 22, 1024, 2048, 3),
    ("P4-nc26-ub2048-off", 26, 2048, 4096, 0),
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

    def load(self, key, ncmoe, ub, batch, dmax):
        bm.kill_port(PORT)
        engine_mod.kill_orphan_llama_servers(log=lambda n, d: log(f"orphan: {n} {d}"))
        self.hb.set("suite256 load", f"{key} ctx={CTX} nc={ncmoe} ub={ub} d={dmax}")
        cfg = engine_mod.ServerConfig(
            ctx_size=CTX, n_gpu_layers=99, n_cpu_moe=ncmoe,
            cache_type_k="q4_0", cache_type_v="q4_0", flash_attn=True,
            batch_size=batch, ubatch_size=ub, threads=8, threads_batch=8,
            parallel=1, spec_type=("draft-mtp" if dmax else ""), spec_draft_n_max=dmax,
            spec_draft_p_min=-1.0, backend_sampling=bool(dmax),
            moe_cache_mib=0, moe_cache_cpu_share=0.0,
            port=PORT, log_verbosity=3, extra_args=list(bm.tensor_overrides(self.brain)))
        self.brain.apply_placement(cfg)
        self.engine.stop()
        time.sleep(1.5)
        t0 = time.time()
        sampler = bm.PeakSampler(self.telemetry).start()
        try:
            self.engine.start(cfg)
            self.engine.wait_ready(timeout=1800)
        except Exception as e:  # noqa: BLE001
            sampler.stop()
            log(f"LOAD FAILED {key}: {str(e)[:300]}")
            return {"ok": False, "error": str(e)[:500], "load_vram_gib": 0.0}
        sampler.stop()
        bm.wait_idle(BASE, timeout=240)
        time.sleep(2.0)
        got = bm.served_ctx(HOST, PORT)
        vram = sampler.vram_gib()
        info = {"ok": True, "load_vram_gib": round(vram, 3), "load_s": round(time.time() - t0, 1), "served_ctx": got}
        log(f"loaded {key} loadVRAM={vram:.2f} served={got}")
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

    def measure_one(self, key, ncmoe, ub, dmax, passn, cell, kind, prompt, codes, npred, temp):
        run_key = f"{key} pass{passn} {cell} ctx={CTX} ncmoe={ncmoe} ub={ub} d={dmax}"
        if run_key in DONE:
            return None
        self.hb.set("suite256 measure", run_key)
        tk, tp = (1, 1.0) if temp == 0.0 else (20, 0.95)
        m = bm.measure(BASE, self.telemetry, prompt, npred, False, temp, tk, tp)
        out = m.get("output") or ""
        found = len([c for c in codes if c in out]) if codes else None
        row = {"run_key": run_key, "config": key, "pass": passn, "cell": cell, "ts": time.time(),
               "ctx": CTX, "ncmoe": ncmoe, "ubatch": ub, "dmax": dmax,
               "workload": kind, "n_predict": npred, "prompt_tokens": m.get("prompt_tokens"),
               "output_tokens": m.get("output_tokens"), "pp_tps": m.get("prefill_tps"),
               "tg_tps": m.get("decode_tps"), "accept_pct": m.get("accept_pct"),
               "peak_vram_gib": m.get("peak_vram_gib"), "peak_ram_gib": m.get("peak_ram_gib"),
               "pages_in_s": m.get("peak_pages_input"), "needle_found": found,
               "ok": bool(m.get("ok")), "error": m.get("error"), "load": self.load_info}
        save(row)
        log(f"ROW {key:<22} p{passn} {cell:<6} pp={row['pp_tps']} tg={row['tg_tps']} acc={row['accept_pct']} vramP={row['peak_vram_gib']} needle={found}")
        return row

    def run_config(self, cfg):
        key, ncmoe, ub, batch, dmax = cfg
        info = self.load(key, ncmoe, ub, batch, dmax)
        if not info.get("ok"):
            for p in range(1, N + 1):
                for cell in ("retrieval1", "retrieval2", "json1", "prose1"):
                    k = f"{key} pass{p} {cell} loadfail"
                    if k not in DONE:
                        save({"run_key": k, "config": key, "pass": p, "cell": cell, "ts": time.time(),
                              "ctx": CTX, "ncmoe": ncmoe, "ubatch": ub, "dmax": dmax, "ok": False,
                              "error": info.get("error"), "load": info, "pp_tps": 0, "tg_tps": 0})
            return
        self.warm_full()
        time.sleep(5)
        rp, rc = self.doc("retrieval", 8000 - 64 - 64, seed=1000 + CTX)
        jp, jc = self.doc("json", 2000 - 400 - 64, seed=2000 + CTX)
        pp_, pc = self.doc("prose", 2000 - 400 - 64, seed=2000 + CTX)
        for p in range(1, N + 1):
            self.measure_one(key, ncmoe, ub, dmax, p, "retrieval1", "retrieval", rp, rc, 64, 0.0)
            self.measure_one(key, ncmoe, ub, dmax, p, "retrieval2", "retrieval", rp, rc, 64, 0.0)
            self.measure_one(key, ncmoe, ub, dmax, p, "json1", "json", jp, jc, 400, 0.6)
            self.measure_one(key, ncmoe, ub, dmax, p, "prose1", "prose", pp_, pc, 400, 0.6)

    def run(self):
        only = os.environ.get("P256_ONLY", "").strip()
        for cfg in CONFIGS:
            if only and cfg[0] != only:
                continue
            self.run_config(cfg)
        self.engine.stop()
        self.hb.set("suite256-done", "256k probes finished")
        log("SUITE256 DONE\n" + summary())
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
    L = ["=== 256K PROBES (medians) ===", "Record to beat: B1-256k-ub1024 nc26 off: r2pp 418.0, mean-tg 31.6, peakP 12.73"]
    for cfg in CONFIGS:
        key = cfg[0]
        cr = [r for r in rows if r.get("config") == key and r.get("ok")]
        L.append(f"--- {key} runs={len(cr)} ---")
        for cell in ("retrieval1", "retrieval2", "json1", "prose1"):
            x = [r for r in cr if r.get("cell") == cell]
            pp = _stat([r.get("pp_tps") for r in x]); tg = _stat([r.get("tg_tps") for r in x])
            L.append(f"  {cell:<6} pp={pp[0]} [{pp[1]}..{pp[2]}] tg={tg[0]} [{tg[1]}..{tg[2]}]")
        peakP = max((float(r.get("peak_vram_gib") or 0) for r in cr), default=0)
        L.append(f"  peakP={peakP:.2f} GiB")
    out = "\n".join(L)
    with open(os.path.join(OUT, "suite256_summary.txt"), "w", encoding="utf-8") as fh:
        fh.write(out + "\n")
    return out


if __name__ == "__main__":
    sys.exit(S().run())
