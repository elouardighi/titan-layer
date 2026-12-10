"""256k-context MTP research: find best MTP config at ctx=256000.

Variants (kv=q4_0 unless noted):
  off        ncmoe=26            (fresh baseline, same prompts)
  d3 ungated ncmoe=28 (tuned +1 if load VRAM > 14.5, max 31)
  d3 p70     ncmoe=28 (tuned)
  d2 ungated ncmoe=28 (tuned)
  d3u q8_0   ncmoe=29 (tuned, last)
Each load measured on JSON + Prose: 16k-token document prompt, 512 out.
Resume-safe via mtp256.jsonl. Always parallel=1, flash_attn on.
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

OUT = os.path.join(ROOT, "data", "bench", "mtp256")
os.makedirs(OUT, exist_ok=True)
JSONL = os.path.join(OUT, "mtp256.jsonl")
LOG = os.path.join(OUT, "mtp256.log")
HOST, PORT = "127.0.0.1", 1235
BASE = f"http://{HOST}:{PORT}"
VRAM_CAP = 14.5
CTX = 256000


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


class S:
    def __init__(self):
        self.telemetry = hardware.Telemetry(disk_letter="C", interval=1.0)
        self.telemetry.start()
        time.sleep(1.2)
        self.brain = Brain()
        self.brain.load(engine_mod.model_path())
        self.engine = engine_mod.Engine(log=lambda n, d: None)
        self.hb = bm.Heartbeat(os.path.join(ROOT, "data", "bench", "heartbeat.json"))
        self.doc_cache = {}
        self.load_info = {}

    def load(self, kv, mtp_label, spec, dn, pmin, ncmoe):
        bm.kill_port(PORT)
        cur = ncmoe
        for attempt in range(4):
            self.hb.set("mtp256 load", f"ctx={CTX} kv={kv} mtp={mtp_label} p_min={pmin} ncmoe={cur}")
            cfg = engine_mod.ServerConfig(
                ctx_size=CTX, n_gpu_layers=99, n_cpu_moe=cur,
                cache_type_k=kv, cache_type_v=kv, flash_attn=True,
                batch_size=2048, ubatch_size=512, threads=8, threads_batch=8,
                parallel=1, spec_type=spec, spec_draft_n_max=dn,
                spec_draft_p_min=pmin, port=PORT, log_verbosity=3,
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
                log(f"LOAD FAILED kv={kv} mtp={mtp_label} ncmoe={cur}: {str(e)[:300]}")
                return {"ok": False, "ncmoe": cur, "error": str(e)[:500], "load_vram_gib": 0.0}
            sampler.stop()
            bm.wait_idle(BASE, timeout=240)
            time.sleep(2.0)
            got = bm.served_ctx(HOST, PORT)
            vram = sampler.vram_gib()
            info = {"ok": True, "ncmoe": cur, "load_vram_gib": round(vram, 3),
                    "load_s": round(time.time() - t0, 1), "served_ctx": got, "attempt": attempt + 1}
            log(f"loaded ctx={CTX} kv={kv} mtp={mtp_label} p_min={pmin} ncmoe={cur} "
                f"loadVRAM={vram:.2f}GiB served={got}")
            if got and got < CTX:
                self.engine.stop()
                return {"ok": False, "ncmoe": cur, "error": f"n_ctx mismatch got {got}",
                        "load_vram_gib": round(vram, 3)}
            if vram > VRAM_CAP and cur < 31:
                log(f"  VRAM {vram:.2f} > cap -> ncmoe {cur}->{cur+1}")
                cur += 1
                self.engine.stop()
                continue
            self.load_info = info
            return info
        return {"ok": False, "ncmoe": cur, "error": "tune exhausted"}

    def prompt(self, kind, target=16384):
        ck = (kind, target)
        if ck in self.doc_cache:
            return self.doc_cache[ck]
        doc, codes = bm.build_document(BASE, target, seed=4242)
        q = {"json": bm.JSON_Q, "prose": bm.PROSE_Q}[kind]
        self.doc_cache[ck] = (doc + q, codes)
        return self.doc_cache[ck]

    def measure_one(self, kv, mtp_label, pmin, ncmoe, kind):
        key = f"256K ctx={CTX} kv={kv} mtp={mtp_label} pmin={pmin} ncmoe={ncmoe} {kind}"
        if key in DONE:
            log(f"skip {key}")
            return
        self.hb.set("mtp256 measure", key)
        ptext, codes = self.prompt(kind)
        m = bm.measure(BASE, self.telemetry, ptext, 512, False, 0.6, 20, 0.95)
        out = m.get("output") or ""
        found = len([c for c in codes if c in out])
        vram = m.get("peak_vram_gib") or 0.0
        stab = "ERROR" if not m.get("ok") else (
            "WDDM_SPILL" if vram > VRAM_CAP + 0.25 else "PASS")
        row = {"run_key": key, "ts": time.time(), "ctx": CTX, "kv": kv, "mtp": mtp_label,
               "p_min": pmin, "ncmoe": ncmoe, "workload": kind,
               "prompt_tokens": m.get("prompt_tokens"), "output_tokens": m.get("output_tokens"),
               "pp_tps": m.get("prefill_tps"), "ttft_s": round((m.get("ttft_ms") or 0) / 1000.0, 2),
               "tg_tps": m.get("decode_tps"), "accept_pct": m.get("accept_pct"),
               "draft_n": m.get("draft_n"), "draft_accepted": m.get("draft_accepted"),
               "peak_vram_gib": vram, "peak_ram_gib": m.get("peak_ram_gib"),
               "disk_mbps": m.get("peak_disk_mbps"), "pages_in_s": m.get("peak_pages_input"),
               "needle_found": found, "stability": stab, "error": m.get("error"),
               "load": self.load_info}
        save(row)
        log(f"ROW ctx={CTX} kv={kv} mtp={mtp_label:<5} p_min={pmin:<5} ncmoe={ncmoe} {kind:<6} "
            f"pp={row['pp_tps']} tg={row['tg_tps']} acc={row['accept_pct']} "
            f"vram={vram} ram={row['peak_ram_gib']} needle={found}/3 {stab}")

    def run(self):
        variants = [
            ("q4_0", "off", "", 0, -1.0, 26),
            ("q4_0", "d3", "draft-mtp", 3, -1.0, 28),
            ("q4_0", "d3", "draft-mtp", 3, 0.70, 28),
            ("q4_0", "d2", "draft-mtp", 2, -1.0, 28),
            ("q8_0", "d3", "draft-mtp", 3, -1.0, 29),
        ]
        for kv, label, spec, dn, pmin, nc in variants:
            # skip whole load if both workloads already done for some ncmoe
            if any(k.startswith(f"256K ctx={CTX} kv={kv} mtp={label} pmin={pmin}") for k in DONE):
                # still need load if a workload missing; fallthrough load is wasteful
                # but DONE keys carry final ncmoe; simplest: check exact missing below
                pass
            info = self.load(kv, label, spec, dn, pmin, nc)
            if not info.get("ok"):
                for kind in ("json", "prose"):
                    key = f"256K ctx={CTX} kv={kv} mtp={label} pmin={pmin} ncmoe={info.get('ncmoe', nc)} {kind}"
                    if key not in DONE:
                        save({"run_key": key, "ts": time.time(), "ctx": CTX, "kv": kv,
                              "mtp": label, "p_min": pmin, "ncmoe": info.get("ncmoe", nc),
                              "workload": kind, "stability": "LOAD_FAIL",
                              "error": info.get("error"), "load": info, "pp_tps": 0,
                              "tg_tps": 0, "ttft_s": 0, "peak_vram_gib": info.get("load_vram_gib", 0),
                              "peak_ram_gib": 0, "accept_pct": None, "needle_found": 0})
                continue
            used = info.get("ncmoe", nc)
            for kind in ("json", "prose"):
                self.measure_one(kv, label, pmin, used, kind)
        self.engine.stop()
        self.hb.set("mtp256-done", "256k MTP research finished")
        log("MTP256 DONE")
        return 0


if __name__ == "__main__":
    sys.exit(S().run())
