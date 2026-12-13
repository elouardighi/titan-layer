"""ISTA GSQ-RCO IQ2_S FULL bench @32K (Phase 4Q): clean IQ2 sweep for best config.
Model on D: (NTFS), PLE shard2 = byte-identical copy of UD shard2 renamed ISTA-style.
Configs (ctx32768 q4_0 d3 -bs, full warm, probe cells x2 passes), needle-gated:
  ISTA32-NC0/3/5/9/13/17-1024 + ISTA32-NC9/13-512
Cells: retrieval1/2 (8k/64 t0), json1/prose1 (2k/400 t0.6). UD 32K refs: Q8BASE tg62.2 pp524.6.
Resume-safe via phase4q/results/bench_ista32k.jsonl. Port 1235 (stop gateway engine first).
Env: ISTA_ONLY=<config key> to run one config; IQ3_CTX overrides ctx (default 32768 here).
"""
from __future__ import annotations

import collections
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

MODEL_PATH = r"D:\models\Qwen4-35B-A3B-GSQ-RCO-IQ2_S-00001-of-00002.gguf"
engine_mod.model_path = lambda: MODEL_PATH  # noqa: E731 (test driver only)

OUT = os.path.join(ROOT, "phase4q", "results")
os.makedirs(OUT, exist_ok=True)
JSONL = os.path.join(OUT, "bench_ista32k.jsonl")
LOG = os.path.join(ROOT, "phase4q", "LOG32K.md")
HOST, PORT = "127.0.0.1", 1235
BASE = f"http://{HOST}:{PORT}"
CTX = int(os.environ.get("IQ3_CTX", "32768"))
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


# key, ncmoe, ubatch, dmax
CONFIGS = [
    ("ISTA32-NC0-1024", 0, 1024, 3),
    ("ISTA32-NC3-1024", 3, 1024, 3),
    ("ISTA32-NC5-1024", 5, 1024, 3),
    ("ISTA32-NC9-1024", 9, 1024, 3),
    ("ISTA32-NC13-1024", 13, 1024, 3),
    ("ISTA32-NC17-1024", 17, 1024, 3),
    ("ISTA32-NC9-512", 9, 512, 3),
    ("ISTA32-NC13-512", 13, 512, 3),
]


def scan_and_save(brain: Brain) -> None:
    byrole = collections.defaultdict(int)
    for t in brain.tensors:
        byrole[t.role] += t.bytes
    scan = {"total_bytes": sum(byrole.values()),
            "roles": {k: v for k, v in sorted(byrole.items(), key=lambda kv: -kv[1])}}
    try:
        from titan_layer.gguf import read_gguf
        g = read_gguf(MODEL_PATH)
        tnames = {12: "Q4_K", 13: "Q5_K", 14: "Q6_K", 23: "IQ4_XS", 17: "IQ2_XS", 16: "IQ2_XXS"}
        types = collections.Counter()
        sample = {}
        for t in g.tensors:
            types[t.ggml_type] += 1
            if t.name.startswith("blk.0.") and "exps" in t.name:
                sample[t.name] = tnames.get(t.ggml_type, str(t.ggml_type))
        scan["tensor_type_ids"] = {str(k): v for k, v in types.items()}
        scan["blk0_expert_types"] = sample
        scan["meta_expert_count"] = (g.meta or {}).get("qwen4exp.expert_count")
        scan["meta_expert_used"] = (g.meta or {}).get("qwen4exp.expert_used_count")
    except Exception as e:  # noqa: BLE001
        scan["gguf_scan_error"] = str(e)[:200]
    with open(os.path.join(OUT, "iq3-scan.json"), "w", encoding="utf-8") as f:
        json.dump(scan, f, indent=1, default=str)
    log(f"SCAN total={scan['total_bytes']/1024**3:.2f} GiB roles={ {k: round(v/1024**3, 2) for k, v in scan['roles'].items()} }")
    log(f"SCAN blk0 types={scan.get('blk0_expert_types')} type_ids={scan.get('tensor_type_ids')}")


class S:
    def __init__(self):
        self.telemetry = hardware.Telemetry(disk_letter="C", interval=1.0)
        self.telemetry.start()
        time.sleep(1.2)
        self.brain = Brain()
        self.brain.load(MODEL_PATH)
        scan_and_save(self.brain)
        self.engine = engine_mod.Engine(log=lambda n, d: None)
        self.engine.telemetry = self.telemetry
        self.hb = bm.Heartbeat(os.path.join(ROOT, "data", "bench", "heartbeat.json"))
        self.doc_cache = {}
        self.load_info = {}

    def load(self, key, ncmoe, ub, dmax):
        bm.kill_port(PORT)
        engine_mod.kill_orphan_llama_servers(log=lambda n, d: log(f"orphan: {n} {d}"))
        self.hb.set("ista32bench load", f"{key} ctx={CTX} nc={ncmoe} ub={ub} d={dmax}")
        cfg = engine_mod.ServerConfig(
            ctx_size=CTX, n_gpu_layers=99, n_cpu_moe=ncmoe,
            cache_type_k="q4_0", cache_type_v="q4_0", flash_attn=True,
            batch_size=2048, ubatch_size=ub, threads=8, threads_batch=8,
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
        run_key = f"{key} pass{passn} {cell} ctx={CTX} kv=q4_0/q4_0 ncmoe={ncmoe} ub={ub} d={dmax} bs=1"
        if run_key in DONE:
            return None
        self.hb.set("ista32bench measure", run_key)
        tk, tp = (1, 1.0) if temp == 0.0 else (20, 0.95)
        m = bm.measure(BASE, self.telemetry, prompt, npred, False, temp, tk, tp)
        out = m.get("output") or ""
        found = len([c for c in codes if c in out]) if codes else None
        row = {"run_key": run_key, "config": key, "pass": passn, "cell": cell, "ts": time.time(),
               "ctx": CTX, "kv": "q4_0/q4_0", "mtp": f"d{dmax}", "ncmoe": ncmoe, "ubatch": ub,
               "backend_sampling": bool(dmax), "workload": kind, "n_predict": npred,
               "prompt_tokens": m.get("prompt_tokens"), "output_tokens": m.get("output_tokens"),
               "pp_tps": m.get("prefill_tps"), "tg_tps": m.get("decode_tps"),
               "accept_pct": m.get("accept_pct"), "peak_vram_gib": m.get("peak_vram_gib"),
               "peak_ram_gib": m.get("peak_ram_gib"), "pages_in_s": m.get("peak_pages_input"),
               "needle_found": found, "ok": bool(m.get("ok")), "error": m.get("error"), "load": self.load_info}
        save(row)
        log(f"ROW {key:<16} p{passn} {cell:<6} pp={row['pp_tps']} tg={row['tg_tps']} acc={row['accept_pct']} vramP={row['peak_vram_gib']} pages={row['pages_in_s']} needle={found}")
        return row

    def run_config(self, cfg):
        key, ncmoe, ub, dmax = cfg
        info = self.load(key, ncmoe, ub, dmax)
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
        only = os.environ.get("ISTA_ONLY", "").strip()
        for cfg in CONFIGS:
            if only and cfg[0] != only:
                continue
            self.run_config(cfg)
        self.engine.stop()
        self.hb.set("ista32bench-done", "ISTA 32K bench finished")
        log("ISTA32K BENCH DONE\n" + summary())
        return 0


def _stat(vals):
    v = sorted(float(x) for x in vals if x is not None)
    return (round(statistics.median(v), 2), round(min(v), 2), round(max(v), 2)) if v else (0.0, 0.0, 0.0)


def summary() -> str:
    rows = []
    for ln in open(JSONL, encoding="utf-8"):
        ln = ln.strip()
        if ln:
            rows.append(json.loads(ln))
    L = ["=== ISTA GSQ IQ2_S FULL BENCH @32K (medians) ===",
         "UD 32K refs: Q8BASE tg62.2 r2pp308 | Q8UB1024 pp524.6 | ISTA@102K NC9 r2pp914.5 med | target beat tg62.2 + needle3/3"]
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
    with open(os.path.join(OUT, "bench_ista32k_summary.txt"), "w", encoding="utf-8") as fh:
        fh.write(out + "\n")
    return out


if __name__ == "__main__":
    sys.exit(S().run())
