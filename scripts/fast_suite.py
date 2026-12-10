"""Fast targeted benchmark suite (16 runs max) for Qwen4-35B-A3B UD-Q4_K_M.

Sections:
  PP    4 loads: ctx 32768/102400 x mtp off/d3, kv=q4_0, ncmoe=22, 8k prompt, 64 out
  RES   residency A(=PP 102k off)/B/C on that load: warm 0 / 50% / 100%+probe
  PK    6 loads: ctx 51200/102400 x {d3 ungated, d3 pmin0.70, d4 pmin0.70},
        each measured on JSON + Prose (2k prompt, 400 out)
  MAX   4 loads: ctx 131072..262144, mtp off, kv=q4_0, ncmoe tuned 21..23,
        90%-fill 3-needle retrieval (256 out) + short JSON check

Run count billed: PP4 + RES extra2 + PK6 + MAX4 = 16 (RES A reuses PP run).
Caps: VRAM <= 14.5 GiB, RAM <= 14.5 GiB (reported; rows flagged).
Always: --parallel 1, flash_attn on, lazy on, cache_ram 0, per_layer table on CPU.
Resume-safe via fast_suite.jsonl (completed run_keys are skipped).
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

OUT = os.path.join(ROOT, "data", "bench", "fast_suite")
os.makedirs(OUT, exist_ok=True)
JSONL = os.path.join(OUT, "fast_suite.jsonl")
LOG = os.path.join(OUT, "fast_suite.log")
HOST, PORT = "127.0.0.1", 1235
BASE = f"http://{HOST}:{PORT}"
VRAM_CAP, RAM_CAP = 14.5, 14.5
GIB = bm.GIB


def log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


DONE: set[str] = set()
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


class Suite:
    def __init__(self):
        self.telemetry = hardware.Telemetry(disk_letter="C", interval=1.0)
        self.telemetry.start()
        time.sleep(1.2)
        self.brain = Brain()
        self.brain.load(engine_mod.model_path())
        self.engine = engine_mod.Engine(log=lambda n, d: None)
        self.hb = bm.Heartbeat(os.path.join(ROOT, "data", "bench", "heartbeat.json"))
        self.hb.set("fast-suite", "starting")
        self.doc_cache: dict = {}
        self.load_info: dict = {}

    # ------------------------------------------------------------------ load
    def load(self, ctx: int, kv: str, mtp_label: str, spec_type: str, draft_n: int,
             p_min: float, ncmoe: int, tune_ncmoe: bool = False) -> dict:
        """Load one config. If tune_ncmoe and load VRAM > cap, retry ncmoe+1 (<=23)."""
        bm.kill_port(PORT)
        cur = ncmoe
        for attempt in range(3):
            self.hb.set("fast-suite load",
                        f"ctx={ctx} kv={kv} mtp={mtp_label} p_min={p_min} ncmoe={cur}")
            cfg = engine_mod.ServerConfig(
                ctx_size=ctx, n_gpu_layers=99, n_cpu_moe=cur,
                cache_type_k=kv, cache_type_v=kv, flash_attn=True,
                batch_size=2048, ubatch_size=512, threads=8, threads_batch=8,
                parallel=1, spec_type=spec_type, spec_draft_n_max=draft_n,
                spec_draft_p_min=p_min, port=PORT, log_verbosity=3,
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
                log(f"LOAD FAILED ctx={ctx} ncmoe={cur}: {str(e)[:300]}")
                return {"ok": False, "ncmoe": cur, "error": str(e)[:500],
                        "load_s": round(time.time() - t0, 1), "load_vram_gib": 0.0}
            sampler.stop()
            bm.wait_idle(BASE, timeout=240)
            time.sleep(2.0)
            got = bm.served_ctx(HOST, PORT)
            vram = sampler.vram_gib()
            info = {"ok": True, "ncmoe": cur, "load_vram_gib": round(vram, 3),
                    "load_s": round(time.time() - t0, 1), "served_ctx": got, "attempt": attempt + 1}
            log(f"loaded ctx={ctx} kv={kv} mtp={mtp_label} p_min={p_min} ncmoe={cur} "
                f"in {info['load_s']}s loadVRAM={vram:.2f}GiB served_ctx={got}")
            if got and got < ctx:
                self.engine.stop()
                return {"ok": False, "ncmoe": cur, "error": f"n_ctx mismatch got {got}",
                        "load_s": info["load_s"], "load_vram_gib": round(vram, 3)}
            if tune_ncmoe and vram > VRAM_CAP and cur < 23:
                log(f"  load VRAM {vram:.2f} > cap -> ncmoe {cur}->{cur+1}")
                cur += 1
                self.engine.stop()
                continue
            self.load_info = info
            return info
        return {"ok": False, "ncmoe": cur, "error": "tune exhausted"}

    # ---------------------------------------------------------------- prompts
    def prompt(self, kind: str, target: int, seed: int) -> tuple[str, list[str]]:
        ck = (kind, target, seed)
        if ck in self.doc_cache:
            return self.doc_cache[ck]
        doc, codes = bm.build_document(BASE, target, seed=seed)
        q = {"retrieval": bm.RETRIEVAL_Q, "json": bm.JSON_Q, "prose": bm.PROSE_Q}[kind]
        self.doc_cache[ck] = (doc + q, codes)
        return self.doc_cache[ck]

    # ---------------------------------------------------------------- measure
    def run_measure(self, section: str, run_key: str, ctx: int, kv: str, mtp_label: str,
                    p_min: float, ncmoe: int, kind: str, prompt_text: str, codes: list[str],
                    n_predict: int, warm_gib: float = 0.0, temp: float = 0.0) -> dict:
        if run_key in DONE:
            log(f"skip (resume): {run_key}")
            return {"run_key": run_key, "skipped": True}
        self.hb.set("fast-suite measure",
                    f"{section} ctx={ctx} kv={kv} mtp={mtp_label} p_min={p_min} ncmoe={ncmoe} {kind}")
        top_k, top_p = (1, 1.0) if temp == 0.0 else (20, 0.95)
        m = bm.measure(BASE, self.telemetry, prompt_text, n_predict, False, temp, top_k, top_p)
        out = m.get("output") or ""
        found = [c for c in codes if c in out] if codes else []
        vram = m.get("peak_vram_gib") or 0.0
        ram = m.get("peak_ram_gib") or 0.0
        if not m.get("ok"):
            stab = "ERROR"
        elif vram > VRAM_CAP + 0.25:
            stab = "WDDM_SPILL"
        elif kind == "retrieval" and codes and len(found) < 3:
            stab = "CHECK_FAIL"
        elif ram > RAM_CAP + 0.25:
            stab = "RAM_OVER"
        else:
            stab = "PASS"
        row = {
            "run_key": run_key, "section": section, "ts": time.time(),
            "ctx": ctx, "kv": kv, "mtp": mtp_label, "p_min": p_min, "ncmoe": ncmoe,
            "workload": kind, "n_predict": n_predict, "warm_gib": warm_gib,
            "prompt_tokens": m.get("prompt_tokens"), "output_tokens": m.get("output_tokens"),
            "pp_tps": m.get("prefill_tps"), "ttft_s": round((m.get("ttft_ms") or 0) / 1000.0, 3),
            "tg_tps": m.get("decode_tps"),
            "accept_pct": m.get("accept_pct"), "draft_n": m.get("draft_n"),
            "draft_accepted": m.get("draft_accepted"),
            "peak_vram_gib": vram, "peak_ram_gib": ram,
            "disk_mbps": m.get("peak_disk_mbps"), "disk_queue": m.get("peak_disk_queue"),
            "pages_in_s": m.get("peak_pages_input"),
            "needle_found": len(found) if codes else None, "needles": codes,
            "stability": stab, "error": m.get("error"), "load": self.load_info,
            "output_head": out[:300],
        }
        save(row)
        log(f"ROW {section:4s} ctx={ctx:<7} kv={kv} mtp={mtp_label:<12} p_min={p_min:<5} "
            f"ncmoe={ncmoe:<3} {kind:<9} pp={row['pp_tps']} tg={row['tg_tps']} "
            f"acc={row['accept_pct']} vram={vram} ram={ram} needle={row['needle_found']} {stab}")
        return row

    def wait_warm(self, timeout: float = 900) -> dict:
        t0 = time.time()
        while time.time() - t0 < timeout:
            st = getattr(self.brain, "warm_state", {}) or {}
            if not st.get("active"):
                return st
            time.sleep(2.0)
        return getattr(self.brain, "warm_state", {}) or {}

    # ------------------------------------------------------------------ suite
    def run(self) -> int:
        log(f"inventory: {self.brain.meta.get('tensor_count')} tensors arch={self.brain.meta.get('architecture')}")
        # ---- PP + Residency (102400 q4_0 ncmoe22 mtp off load shared) ----
        pp8 = 8000
        for ctx, mtp_label, spec, dn, pmin in (
                (32768, "off", "", 0, -1.0), (32768, "d3", "draft-mtp", 3, -1.0),
                (102400, "off", "", 0, -1.0), (102400, "d3", "draft-mtp", 3, -1.0)):
            key = f"PP ctx={ctx} kv=q4_0 mtp={mtp_label} pmin={pmin} ncmoe=22"
            if key in DONE and not (ctx == 102400 and mtp_label == "off"):
                continue
            info = self.load(ctx, "q4_0", mtp_label, spec, dn, pmin, 22)
            if not info.get("ok"):
                if key not in DONE:
                    save({"run_key": key, "section": "PP", "ctx": ctx, "kv": "q4_0",
                          "mtp": mtp_label, "p_min": pmin, "ncmoe": 22, "workload": "retrieval",
                          "stability": "LOAD_FAIL", "error": info.get("error"), "load": info,
                          "pp_tps": 0, "tg_tps": 0, "peak_vram_gib": info.get("load_vram_gib", 0),
                          "peak_ram_gib": 0, "ttft_s": 0, "accept_pct": None,
                          "needle_found": 0, "warm_gib": 0.0, "ts": time.time()})
                continue
            prompt, codes = self.prompt("retrieval", pp8 - 64 - 64, seed=1000 + ctx)
            row = self.run_measure("PP", key, ctx, "q4_0", mtp_label, pmin, 22,
                                   "retrieval", prompt, codes, 64)
            # Residency A/B/C share the 102400 off load (A == the PP row above)
            if ctx == 102400 and mtp_label == "off" and not row.get("skipped"):
                a_row = dict(row)
                a_row["run_key"] = "RES A ctx=102400 kv=q4_0 mtp=off pmin=-1.0 ncmoe=22"
                a_row["section"] = "RES"
                save(a_row)
                log(f"ROW RES  ctx=102400  kv=q4_0 mtp=off          p_min=-1.0  ncmoe=22 A(cold, =PP row)")
                # B: warm 50%
                w = self.brain.warm(0.5)
                target = (w or {}).get("target") or (self.brain.warm_state or {}).get("target", 0)
                self.wait_warm()
                self.run_measure("RES", "RES B ctx=102400 kv=q4_0 mtp=off pmin=-1.0 ncmoe=22",
                                 102400, "q4_0", "off", -1.0, 22, "retrieval", prompt, codes, 64,
                                 warm_gib=round((target or 0) / GIB, 3))
                log("ROW RES  ctx=102400  kv=q4_0 mtp=off          p_min=-1.0  ncmoe=22 B(warm50%)")
                # C: warm 100% + probe
                w = self.brain.warm(1.0)
                target = (w or {}).get("target") or (self.brain.warm_state or {}).get("target", 0)
                self.wait_warm()
                try:
                    probe = self.brain.probe_expert_reads()
                except Exception as e:  # noqa: BLE001
                    probe = {"error": str(e)[:300]}
                crow = self.run_measure("RES", "RES C ctx=102400 kv=q4_0 mtp=off pmin=-1.0 ncmoe=22",
                                        102400, "q4_0", "off", -1.0, 22, "retrieval", prompt, codes, 64,
                                        warm_gib=round((target or 0) / GIB, 3))
                if crow and not crow.get("skipped"):
                    crow["probe"] = probe
                log(f"ROW RES  ctx=102400  kv=q4_0 mtp=off          p_min=-1.0  ncmoe=22 C(warm100%+probe) probe={str(probe)[:200]}")

        # ---- PK: 6 loads x (JSON + Prose) ----
        pk_variants = (("d3ungated", "draft-mtp", 3, -1.0, "d3"),
                       ("d3p70", "draft-mtp", 3, 0.70, "d3"),
                       ("d4p70", "draft-mtp", 4, 0.70, "d4"))
        for ctx in (51200, 102400):
            docs = {}
            for vname, spec, dn, pmin, short in pk_variants:
                key0 = f"PK ctx={ctx} kv=q4_0 mtp={short} v={vname} pmin={pmin} ncmoe=22"
                both_done = (key0 + " json") in DONE and (key0 + " prose") in DONE
                if both_done:
                    continue
                info = self.load(ctx, "q4_0", short, spec, dn, pmin, 22)
                if not info.get("ok"):
                    for wl in ("json", "prose"):
                        k = key0 + " " + wl
                        if k not in DONE:
                            save({"run_key": k, "section": "PK", "ctx": ctx, "kv": "q4_0",
                                  "mtp": short, "p_min": pmin, "ncmoe": 22, "workload": wl,
                                  "stability": "LOAD_FAIL", "error": info.get("error"),
                                  "load": info, "pp_tps": 0, "tg_tps": 0, "ttft_s": 0,
                                  "peak_vram_gib": 0, "peak_ram_gib": 0, "accept_pct": None,
                                  "needle_found": None, "warm_gib": 0.0, "ts": time.time()})
                    continue
                for wl in ("json", "prose"):
                    if wl not in docs:
                        docs[wl] = self.prompt(wl, 2000 - 400 - 64, seed=2000 + ctx)
                    ptext, codes = docs[wl]
                    self.run_measure("PK", key0 + " " + wl, ctx, "q4_0", short, pmin, 22,
                                     wl, ptext, codes, 400, temp=0.6)

        # ---- MAX context steps ----
        for ctx, nc in ((131072, 21), (163840, 22), (204800, 22), (262144, 23)):
            key = f"MAX ctx={ctx} kv=q4_0 mtp=off pmin=-1.0 ncmoe={nc}"
            if key in DONE:
                continue
            info = self.load(ctx, "q4_0", "off", "", 0, -1.0, nc, tune_ncmoe=True)
            if not info.get("ok"):
                save({"run_key": key, "section": "MAX", "ctx": ctx, "kv": "q4_0", "mtp": "off",
                      "p_min": -1.0, "ncmoe": nc, "workload": "retrieval", "stability": "LOAD_FAIL",
                      "error": info.get("error"), "load": info, "pp_tps": 0, "tg_tps": 0,
                      "ttft_s": 0, "peak_vram_gib": info.get("load_vram_gib", 0), "peak_ram_gib": 0,
                      "accept_pct": None, "needle_found": 0, "warm_gib": 0.0, "ts": time.time()})
                continue
            nc_used = info.get("ncmoe", nc)
            if nc_used != nc:
                key = f"MAX ctx={ctx} kv=q4_0 mtp=off pmin=-1.0 ncmoe={nc_used}"
            target = max(2048, int(ctx * 0.90) - 256 - 64)
            prompt, codes = self.prompt("retrieval", target, seed=1000 + ctx)
            self.run_measure("MAX", key, ctx, "q4_0", "off", -1.0, nc_used,
                             "retrieval", prompt, codes, 256)
            jp, jcodes = self.prompt("json", 2000 - 128 - 64, seed=3000 + ctx)
            jrow = self.run_measure("MAXJSON", key + " jsoncheck", ctx, "q4_0", "off", -1.0,
                                    nc_used, "json", jp, jcodes, 128, temp=0.6)
            log(f"MAXJSON ctx={ctx} ok={jrow.get('ok') if isinstance(jrow, dict) else '?'} "
                f"tg={jrow.get('tg_tps') if isinstance(jrow, dict) else '?'}")

        self.engine.stop()
        self.hb.set("fast-suite-done", "fast suite finished")
        summary = self.write_summary()
        log("FAST SUITE DONE\n" + summary)
        return 0

    # ---------------------------------------------------------------- summary
    def write_summary(self) -> str:
        rows = []
        for ln in open(JSONL, encoding="utf-8"):
            ln = ln.strip()
            if ln:
                rows.append(json.loads(ln))

        def cli(r: dict) -> str:
            a = (f"llama-server -m <Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf> -c {r['ctx']} "
                 f"-ctk {r['kv']} -ctv {r['kv']} -fa on -np 1 -ncmoe {r['ncmoe']} "
                 f"-ngl 99 --lazy-mode on --cache-ram 0 -ot \".*per_layer_token_embd.*=CPU\"")
            if r.get("mtp") not in (None, "off"):
                dn = 4 if str(r.get("mtp")).startswith("d4") else 3
                a += f" --spec-type draft-mtp --spec-draft-n-max {dn}"
                pm = r.get("p_min")
                if pm is not None and float(pm) >= 0:
                    a += f" --spec-draft-p-min {float(pm):.2f}"
            return a

        def ok(r):
            return r.get("stability") == "PASS"

        pp_rows = [r for r in rows if r.get("section") == "PP" and ok(r)]
        best_pp = max(pp_rows, key=lambda r: float(r.get("pp_tps") or 0), default=None)
        pk_rows = [r for r in rows if r.get("section") == "PK" and ok(r)]
        best_pk = max(pk_rows, key=lambda r: float(r.get("tg_tps") or 0), default=None)
        # speedup vs d3-ungated baseline per (ctx, workload)
        base_tg = {}
        for r in pk_rows:
            if float(r.get("p_min") if r.get("p_min") is not None else -1) < 0:
                base_tg[(r.get("ctx"), r.get("workload"))] = float(r.get("tg_tps") or 0)
        max_rows = [r for r in rows if r.get("section") == "MAX" and r.get("workload") == "retrieval"]
        best_max = None
        for r in sorted(max_rows, key=lambda x: x.get("ctx") or 0, reverse=True):
            if ok(r):
                best_max = r
                break
        L = []
        L.append("=== FAST SUITE SUMMARY ===")
        L.append(f"rows={len(rows)} PP={sum(1 for r in rows if r.get('section')=='PP')} "
                 f"RES={sum(1 for r in rows if r.get('section')=='RES')} "
                 f"PK={sum(1 for r in rows if r.get('section')=='PK')} "
                 f"MAX={sum(1 for r in rows if r.get('section')=='MAX')}")
        def show(title, r):
            if not r:
                L.append(f"{title}: none PASS"); return
            L.append(f"{title}: ctx={r.get('ctx')} kv={r.get('kv')} mtp={r.get('mtp')} "
                     f"p_min={r.get('p_min')} ncmoe={r.get('ncmoe')} pp={r.get('pp_tps')} "
                     f"tg={r.get('tg_tps')} acc={r.get('accept_pct')} vram={r.get('peak_vram_gib')} "
                     f"ram={r.get('peak_ram_gib')} needle={r.get('needle_found')}")
            L.append(f"  CLI: {cli(r)}")
        show("(1) Best PP", best_pp)
        show("(2) Best TK/s", best_pk)
        show("(3) Best Max Context", best_max)
        L.append("PK speedup vs d3-ungated (same ctx+workload):")
        for r in pk_rows:
            b = base_tg.get((r.get("ctx"), r.get("workload")))
            sp = round(float(r.get("tg_tps") or 0) / b, 3) if b else None
            L.append(f"  ctx={r.get('ctx')} {r.get('workload')} mtp={r.get('mtp')} p_min={r.get('p_min')} "
                     f"ncmoe={r.get('ncmoe')} tg={r.get('tg_tps')} acc={r.get('accept_pct')} speedup={sp}")
        out = "\n".join(L)
        with open(os.path.join(OUT, "fast_suite_summary.txt"), "w", encoding="utf-8") as f:
            f.write(out + "\n")
        return out


if __name__ == "__main__":
    sys.exit(Suite().run())
