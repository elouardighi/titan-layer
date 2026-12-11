"""32k gate suite (TITAN ENGINE Phase 0/1/2): find fastest single-stream config at ctx32768.

Configs (all full-warm, ub/bs as noted, MTP d3 ungated unless off):
  BASE32   q4_0 nc21 ub512  -bs          (32k adaptation of promoted CAND4)
  UB1024   q4_0 nc21 ub1024 -bs          (prefill breakthrough candidate)
  MOECACHE q4_0 nc21 ub512  -bs moe-cache-mib 512
  NC17     q4_0 nc17 ub512  -bs          (more experts on GPU)
  Q8BASE   q8_0 nc21 ub512  -bs          (main-matrix tg61.0 shape + -bs)
Cells per pass: retrieval1/2 (8k/64), json1/2 + prose1/2 (2k/400). N=3 passes.
Then Phase 2: batched aggregate throughput (MTP off, parallel slots).
Resume-safe via engine32.jsonl.
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import statistics
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import bench_matrix as bm  # noqa: E402
from titan_layer import engine as engine_mod, hardware  # noqa: E402
from titan_layer.brain import Brain  # noqa: E402

OUT = os.path.join(ROOT, "data", "bench", "engine32")
os.makedirs(OUT, exist_ok=True)
JSONL = os.path.join(OUT, "engine32.jsonl")
LOG = os.path.join(OUT, "engine32.log")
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


# key, kvk, kvv, ncmoe, dmax, ub, moe_cache_mib
CONFIGS = [
    ("BASE32", "q4_0", "q4_0", 21, 3, 512, 0),
    ("UB1024", "q4_0", "q4_0", 21, 3, 1024, 0),
    ("MOECACHE512", "q4_0", "q4_0", 21, 3, 512, 512),
    ("NC17", "q4_0", "q4_0", 17, 3, 512, 0),
    ("Q8BASE", "q8_0", "q8_0", 21, 3, 512, 0),
    ("Q8UB1024", "q8_0", "q8_0", 21, 3, 1024, 0),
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

    def load(self, key, kvk, kvv, ncmoe, dmax, ub, moe_cache, parallel=1, ctx=CTX, mtp=True):
        bm.kill_port(PORT)
        engine_mod.kill_orphan_llama_servers(log=lambda n, d: log(f"orphan: {n} {d}"))
        self.hb.set("engine32 load", f"{key} ctx={ctx} kv={kvk}/{kvv} ncmoe={ncmoe} ub={ub} par={parallel}")
        cfg = engine_mod.ServerConfig(
            ctx_size=ctx, n_gpu_layers=99, n_cpu_moe=ncmoe,
            cache_type_k=kvk, cache_type_v=kvv, flash_attn=True,
            batch_size=2048, ubatch_size=ub, threads=8, threads_batch=8,
            parallel=parallel, spec_type=("draft-mtp" if mtp else ""),
            spec_draft_n_max=(dmax if mtp else 0),
            spec_draft_p_min=-1.0, backend_sampling=True,
            moe_cache_mib=moe_cache, moe_cache_cpu_share=0.0,
            port=PORT, log_verbosity=3, extra_args=list(bm.tensor_overrides(self.brain)))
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
        log(f"loaded {key} ctx={ctx} kv={kvk}/{kvv} ncmoe={ncmoe} ub={ub} moe={moe_cache} par={parallel} "
            f"loadVRAM={vram:.2f} served={got}")
        # parallel>1: served per-slot ctx = total/parallel is expected, not a mismatch
        expect = ctx // parallel if parallel and parallel > 1 else ctx
        if got and got < expect:
            self.engine.stop()
            return {"ok": False, "ncmoe": ncmoe, "error": f"n_ctx mismatch got {got} expect>={expect}",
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

    def measure_one(self, key, kvk, kvv, ncmoe, ub, moe_cache, passn, cell, kind, prompt, codes, npred, temp):
        run_key = f"{key} pass{passn} {cell} ctx={CTX} kv={kvk}/{kvv} ncmoe={ncmoe} ub={ub} moe={moe_cache}"
        if run_key in DONE:
            return None
        self.hb.set("engine32 measure", run_key)
        tk, tp = (1, 1.0) if temp == 0.0 else (20, 0.95)
        m = bm.measure(BASE, self.telemetry, prompt, npred, False, temp, tk, tp)
        out = m.get("output") or ""
        found = len([c for c in codes if c in out]) if codes else None
        row = {"run_key": run_key, "config": key, "pass": passn, "cell": cell, "ts": time.time(),
               "ctx": CTX, "kv": f"{kvk}/{kvv}", "mtp": "d3", "p_min": -1.0, "ncmoe": ncmoe,
               "ubatch": ub, "moe_cache_mib": moe_cache, "backend_sampling": True,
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
        log(f"ROW {key:<12} p{passn} {cell:<6} {kind:<9} pp={row['pp_tps']} tg={row['tg_tps']} "
            f"acc={row['accept_pct']} vramP={row['peak_vram_gib']} pages={row['pages_in_s']} needle={found}")
        return row

    def run_config(self, cfg):
        key, kvk, kvv, ncmoe, dmax, ub, moe_cache = cfg
        info = self.load(key, kvk, kvv, ncmoe, dmax, ub, moe_cache)
        cells = ("retrieval1", "retrieval2", "json1", "json2", "prose1", "prose2")
        if not info.get("ok"):
            for p in range(1, N + 1):
                for cell in cells:
                    k = f"{key} pass{p} {cell} ctx={CTX} kv={kvk}/{kvv} ncmoe={ncmoe} ub={ub} moe={moe_cache}"
                    if k not in DONE:
                        save({"run_key": k, "config": key, "pass": p, "cell": cell, "ts": time.time(),
                              "ctx": CTX, "kv": f"{kvk}/{kvv}", "mtp": "d3", "p_min": -1.0,
                              "ncmoe": ncmoe, "ubatch": ub, "moe_cache_mib": moe_cache,
                              "backend_sampling": True, "workload": "loadfail",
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
            self.measure_one(key, kvk, kvv, ncmoe, ub, moe_cache, p, "retrieval1", "retrieval", rp, rc, 64, 0.0)
            self.measure_one(key, kvk, kvv, ncmoe, ub, moe_cache, p, "retrieval2", "retrieval", rp, rc, 64, 0.0)
            self.measure_one(key, kvk, kvv, ncmoe, ub, moe_cache, p, "json1", "json", jp, jc, 400, 0.6)
            self.measure_one(key, kvk, kvv, ncmoe, ub, moe_cache, p, "json2", "json", jp, jc, 400, 0.6)
            self.measure_one(key, kvk, kvv, ncmoe, ub, moe_cache, p, "prose1", "prose", pp_, pc, 400, 0.6)
            self.measure_one(key, kvk, kvv, ncmoe, ub, moe_cache, p, "prose2", "prose", pp_, pc, 400, 0.6)

    # ---- Phase 2: batched aggregate throughput (MTP off; parallel slots) ----
    def batch_phase(self):
        key = "BATCH-par16"
        if f"{key} done" in DONE:
            return
        # ctx 131072 total with parallel 16 -> per-slot 8192 if divided; logged via /props
        info = self.load(key, "q4_0", "q4_0", 21, 0, 512, 0, parallel=16, ctx=131072, mtp=False)
        if not info.get("ok"):
            save({"run_key": f"{key} done", "config": key, "cell": "batch", "ts": time.time(),
                  "ok": False, "error": info.get("error"), "load": info})
            return
        self.warm_full()
        time.sleep(5)
        doc, _codes = self.doc("json", 2000 - 400 - 64, seed=2000 + CTX)
        prompt = doc + bm.JSON_Q
        sampler = bm.PeakSampler(self.telemetry).start()

        def one(i):
            body = {"prompt": prompt, "n_predict": 256, "temperature": 0.6, "top_k": 20,
                    "top_p": 0.95, "cache_prompt": False, "stream": False, "seed": 1000 + i}
            req = urllib.request.Request(BASE + "/completions", data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=1800) as r:
                return json.loads(r.read() or b"{}")

        for conc in (8, 16):
            rk = f"{key} conc{conc}"
            if rk in DONE:
                continue
            self.hb.set("engine32 batch", f"{key} conc={conc}")
            t0 = time.time()
            toks = 0
            errs = 0
            with concurrent.futures.ThreadPoolExecutor(max_workers=conc) as ex:
                for fut in concurrent.futures.as_completed([ex.submit(one, i) for i in range(conc)]):
                    try:
                        r = fut.result()
                        toks += int((r.get("timings") or {}).get("predicted_n") or 0)
                    except Exception:  # noqa: BLE001
                        errs += 1
            wall = time.time() - t0
            agg = round(toks / wall, 1) if wall else 0.0
            row = {"run_key": rk, "config": key, "cell": f"batch{conc}", "ts": time.time(),
                   "ctx": 131072, "parallel": 16, "concurrency": conc, "n_predict": 256,
                   "output_tokens": toks, "wall_s": round(wall, 1), "agg_tps": agg,
                   "per_stream_tps": round(agg / conc, 1) if conc else 0, "errors": errs,
                   "peak_vram_gib": round(sampler.vram_gib(), 3),
                   "peak_vram_ded_gib": round(sampler.peak_vram_ded / 1024**3, 3),
                   "peak_ram_gib": round(sampler.peak_ram / 1024**3, 3),
                   "ok": errs == 0, "load": self.load_info}
            save(row)
            log(f"BATCH conc={conc}: tokens={toks} wall={wall:.1f}s agg={agg} tok/s per-stream={row['per_stream_tps']} errs={errs}")
        sampler.stop()
        save({"run_key": f"{key} done", "config": key, "cell": "batch", "ts": time.time(), "ok": True})

    def run(self):
        only = os.environ.get("ENGINE32_ONLY", "").strip()
        for cfg in CONFIGS:
            if only and cfg[0] != only:
                continue
            self.run_config(cfg)
        if not only or only == "BATCH-par16":
            try:
                self.batch_phase()
            except Exception as e:  # noqa: BLE001
                log(f"batch phase failed (non-fatal): {e}")
        self.engine.stop()
        self.hb.set("engine32-done", "32k gate suite finished")
        log("ENGINE32 DONE\n" + summary())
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
    L = ["=== 32K GATE SUITE (medians) ===",
         "Locked main-matrix refs: q8 d3 json tg61.0 (nc21) · q4 off retrieval pp260.0 (nc19)"]
    med = {}
    for cfg in CONFIGS:
        key = cfg[0]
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

    base_tg = mean_tg("BASE32")
    L.append(f"BASE32 mean-tg={base_tg:.2f}")
    for cfg in CONFIGS:
        key = cfg[0]
        if key == "BASE32":
            continue
        mtg = mean_tg(key)
        r2pp = float(med.get(key, {}).get("retrieval2", {}).get("pp") or 0)
        bpp = float(med.get("BASE32", {}).get("retrieval2", {}).get("pp") or 0)
        peakP = float(med.get(key, {}).get("peakP") or 99)
        L.append(f"{key}: mean-tg={mtg:.2f} ({(mtg/base_tg*100 if base_tg else 0):.1f}% of BASE32) "
                 f"r2pp={r2pp} (BASE32 {bpp}) peakP={peakP:.2f} -> "
                 f"{'FASTER' if mtg > base_tg and r2pp >= bpp and peakP <= 14.5 else 'no-promote'}")
    for r in rows:
        if r.get("config") == "BATCH-par16" and r.get("cell", "").startswith("batch"):
            L.append(f"BATCH conc={r.get('concurrency')}: agg={r.get('agg_tps')} tok/s "
                     f"per-stream={r.get('per_stream_tps')} wall={r.get('wall_s')}s errs={r.get('errors')} "
                     f"vramP={r.get('peak_vram_gib')}")
    out = "\n".join(L)
    with open(os.path.join(OUT, "engine32_summary.txt"), "w", encoding="utf-8") as fh:
        fh.write(out + "\n")
    return out


if __name__ == "__main__":
    sys.exit(S().run())
