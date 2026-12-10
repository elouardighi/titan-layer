"""
TITAN LAB - controlled experiments on the real engine.

Every experiment starts the actual llama-server with a real configuration,
sends real requests and stores what llama.cpp reports.  Configurations that
fail to load, fail the numerical consistency gate or fail the retrieval gate
are rejected and recorded as such.
"""
from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
import threading
import time
import traceback
from dataclasses import asdict
from typing import Any, Callable

from . import bench, engine as engine_mod

ROOT = engine_mod.ROOT
CONFIG_DIR = os.path.join(ROOT, "configs")
DB_PATH = os.path.join(engine_mod.DATA_DIR, "titan.db")

QUALITY_PROMPT = ("Explain in two short sentences why a write-ahead log makes crash recovery "
                  "possible in a storage engine.")
NEEDLE_PROMPT_CTX = 4096


class LabDB:
    def __init__(self, path: str = DB_PATH):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.lock = threading.Lock()
        self.con = sqlite3.connect(path, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.executescript("""
        CREATE TABLE IF NOT EXISTS experiments (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, name TEXT, kind TEXT,
            status TEXT, notes TEXT, best_run_id INTEGER);
        CREATE TABLE IF NOT EXISTS runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, experiment_id INTEGER, ts REAL,
            config_id TEXT, phase TEXT, ctx_target INTEGER, prompt_tokens INTEGER,
            generated_tokens INTEGER, prefill_tps REAL, decode_tps REAL, ttft_ms REAL,
            total_s REAL, peak_vram INTEGER, peak_ram INTEGER, peak_disk REAL,
            needle_ok INTEGER, ok INTEGER, error TEXT, output_hash TEXT,
            mean_logprob REAL, tokens_json TEXT, config_json TEXT);
        CREATE INDEX IF NOT EXISTS idx_runs_exp ON runs(experiment_id);
        CREATE TABLE IF NOT EXISTS configs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, name TEXT, profile TEXT,
            json TEXT, score REAL, source TEXT);
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, level TEXT, source TEXT, message TEXT);
        """)
        self.con.commit()

    def event(self, level: str, source: str, message: str) -> None:
        with self.lock:
            self.con.execute("INSERT INTO events(ts,level,source,message) VALUES(?,?,?,?)",
                             (time.time(), level, source, message))
            self.con.commit()

    def new_experiment(self, name: str, kind: str, notes: str = "") -> int:
        with self.lock:
            cur = self.con.execute(
                "INSERT INTO experiments(ts,name,kind,status,notes) VALUES(?,?,?,?,?)",
                (time.time(), name, kind, "running", notes))
            self.con.commit()
            return int(cur.lastrowid)

    def finish_experiment(self, eid: int, status: str, notes: str = "") -> None:
        with self.lock:
            self.con.execute("UPDATE experiments SET status=?, notes=? WHERE id=?", (status, notes, eid))
            self.con.commit()

    def add_run(self, eid: int, m: bench.RunMeasurement, config_json: dict,
                mean_logprob: float | None = None, tokens: list | None = None) -> int:
        with self.lock:
            cur = self.con.execute(
                """INSERT INTO runs(experiment_id,ts,config_id,phase,ctx_target,prompt_tokens,
                   generated_tokens,prefill_tps,decode_tps,ttft_ms,total_s,peak_vram,peak_ram,
                   peak_disk,needle_ok,ok,error,output_hash,mean_logprob,tokens_json,config_json)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (eid, m.ts, m.config_id, m.phase, m.ctx_target, m.prompt_tokens, m.generated_tokens,
                 m.prefill_tps, m.decode_tps, m.ttft_ms, m.total_s, m.peak_vram, m.peak_ram_used,
                 m.peak_disk_read_bps, None if m.needle_ok is None else int(m.needle_ok),
                 int(m.ok), m.error, m.output_hash, mean_logprob,
                 json.dumps(tokens or []), json.dumps(config_json)))
            self.con.commit()
            return int(cur.lastrowid)

    def save_config(self, name: str, profile: str, cfg: dict, score: float, source: str) -> int:
        with self.lock:
            cur = self.con.execute(
                "INSERT INTO configs(ts,name,profile,json,score,source) VALUES(?,?,?,?,?,?)",
                (time.time(), name, profile, json.dumps(cfg), score, source))
            self.con.commit()
            return int(cur.lastrowid)

    def best_config(self, profile: str | None = None) -> dict | None:
        q = "SELECT * FROM configs"
        args: tuple = ()
        if profile:
            q += " WHERE profile=?"
            args = (profile,)
        q += " ORDER BY score DESC LIMIT 1"
        row = self.con.execute(q, args).fetchone()
        return dict(row) if row else None

    def rows(self, table: str, limit: int = 500) -> list[dict]:
        return [dict(r) for r in self.con.execute(
            f"SELECT * FROM {table} ORDER BY id DESC LIMIT ?", (limit,))]


class Lab:
    def __init__(self, eng: engine_mod.Engine, brain=None, telemetry=None, log=None):
        self.eng = eng
        self.brain = brain
        self.telemetry = telemetry
        self.db = LabDB()
        self.log = log or (lambda *a, **k: None)
        self.state = {"active": False, "experiment_id": None, "phase": "idle", "progress": 0.0,
                      "steps": [], "best": None, "message": "", "started_at": None,
                      "finished_at": None, "stop_requested": False}
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.ctx_state: dict = {"active": False, "levels": [], "done": [], "current": None,
                                "started_at": None, "finished_at": None, "message": "",
                                "max_stable": None}

    # ------------------------------------------------------------------ utils
    def base_url(self) -> str:
        return f"http://{self.eng.cfg.host}:{self.eng.cfg.port}"

    def _load(self, cfg: engine_mod.ServerConfig, timeout: float = 900) -> dict:
        self.eng.stop()
        time.sleep(2.0)
        t0 = time.time()
        self.eng.start(cfg)
        self.eng.wait_ready(timeout=timeout)
        load_s = time.time() - t0
        rep = dict(self.eng.load_report)
        rep["load_seconds"] = round(load_s, 2)
        return rep

    def quality_probe(self, base: str) -> dict:
        r = bench.http_json(base + "/completions", {
            "prompt": QUALITY_PROMPT, "n_predict": 24, "temperature": 0.0, "top_k": 1,
            "n_probs": 1, "stream": False})
        toks = r.get("completion_probabilities") or []
        lps = []
        for t in toks:
            lp = t.get("logprob")
            if lp is not None:
                lps.append(float(lp))
        text = r.get("content", "")
        timings = r.get("timings", {})
        return {"text": text, "hash": __import__("hashlib").sha256(text.encode()).hexdigest()[:16],
                "mean_logprob": sum(lps) / len(lps) if lps else None,
                "tokens": [t.get("token") for t in toks],
                "predicted_per_second": timings.get("predicted_per_second"),
                "prompt_per_second": timings.get("prompt_per_second")}

    def needle_test(self, base: str, ctx: int, n_predict: int = 24) -> bench.RunMeasurement:
        prompt, secret, ntok = bench.build_long_prompt(base, ctx)
        m = bench.measure_completion(base, self.telemetry, prompt + bench.QUESTION,
                                     n_predict, config_id=f"ctx{ctx}", phase="context",
                                     ctx_target=ctx, needle=secret)
        m.config_id = f"ctx{ctx}"
        return m

    # ------------------------------------------------------------------ search
    def candidate_configs(self, base_cfg: engine_mod.ServerConfig, n_layers: int = 40) -> list[tuple[str, engine_mod.ServerConfig, dict]]:
        """
        Controlled, single-variable-at-a-time candidates.

        Each entry carries the exact fields it changes so the search can always
        start from the best known configuration and vary one thing.
        """
        cands: list[tuple[str, engine_mod.ServerConfig, dict]] = []

        def clone(delta: dict):
            c = engine_mod.ServerConfig(**base_cfg.to_dict())
            for k, v in delta.items():
                setattr(c, k, v)
            return c

        for ncmoe in (0, 8, 12, 16, 20, 24, 28, 32, 36, 40):
            d = {"n_cpu_moe": ncmoe, "moe_cache_mib": 0, "moe_cache_cpu_share": 0.0}
            cands.append((f"ncmoe={ncmoe}", clone(d), d))
        for cache_mib in (4096, 6144, 8192, 10240):
            d = {"n_cpu_moe": 40, "moe_cache_mib": cache_mib, "moe_cache_cpu_share": 0.0}
            cands.append((f"moe-cache={cache_mib}", clone(d), d))
        d = {"n_cpu_moe": 40, "moe_cache_mib": 8192, "moe_cache_cpu_share": 0.5}
        cands.append(("moe-cache=8192+share0.5", clone(d), d))
        for cache_mib in (2048, 4096):
            d = {"moe_cache_mib": cache_mib}
            cands.append((f"hybrid-cache={cache_mib}", clone(d), d))
        for lm in ("none", "mmap"):
            d = {"load_mode": lm}
            cands.append((f"load={lm}", clone(d), d))
        for ck, cv in (("f16", "f16"), ("q8_0", "q8_0"), ("q8_0", "f16")):
            d = {"cache_type_k": ck, "cache_type_v": cv}
            cands.append((f"kv={ck}/{cv}", clone(d), d))
        for ub in (256, 512, 1024):
            d = {"ubatch_size": ub}
            cands.append((f"ubatch={ub}", clone(d), d))
        for th in (8, 12, 16):
            d = {"threads": th, "threads_batch": th}
            cands.append((f"threads={th}", clone(d), d))
        return cands

    def quick_score(self, cfg: engine_mod.ServerConfig, ncmoe_label: str, ctx: int,
                    n_predict: int = 64, repeats: int = 2, eid: int | None = None,
                    reference: dict | None = None) -> dict:
        cfg_json = cfg.to_dict()
        t0 = time.time()
        try:
            load = self._load(cfg)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "label": ncmoe_label, "error": f"load failed: {e}",
                    "config": cfg_json, "load": None}
        base = self.base_url()
        try:
            q = self.quality_probe(base)
            # warm up: first request after load allocates graphs and raises GPU clocks
            bench.complete(base, "Warm up.", n_predict=8)
            prompt = ("Write a concise technical paragraph about NVMe queue depth and why "
                      "multiple outstanding commands improve random read throughput.")
            samples = []
            for i in range(repeats):
                m = bench.measure_completion(base, self.telemetry, prompt, n_predict,
                                             config_id=ncmoe_label, phase="decode", ctx_target=ctx)
                if eid is not None:
                    self.db.add_run(eid, m, cfg_json, mean_logprob=q.get("mean_logprob"),
                                    tokens=q.get("tokens"))
                if not m.ok:
                    return {"ok": False, "label": ncmoe_label, "error": m.error, "config": cfg_json,
                            "load": load, "quality": q}
                samples.append(m)
            decode = sorted(s.decode_tps for s in samples)[len(samples) // 2]
            prefill = sorted(s.prefill_tps for s in samples)[len(samples) // 2]
            peak_vram = max(s.peak_vram for s in samples)
            peak_ram = max(s.peak_ram_used for s in samples)
            gate = True
            reasons = []
            if reference:
                if reference.get("hash") and q.get("hash") != reference["hash"]:
                    ref_lp = reference.get("mean_logprob")
                    if ref_lp is not None and q.get("mean_logprob") is not None:
                        if abs(q["mean_logprob"] - ref_lp) > 0.15:
                            gate = False
                            reasons.append(f"logprob drift {q['mean_logprob']:.3f} vs {ref_lp:.3f}")
                    else:
                        gate = False
                        reasons.append("quality output differs from reference")
            if not q.get("text", "").strip():
                gate = False
                reasons.append("empty generation")
            return {"ok": gate, "label": ncmoe_label, "config": cfg_json, "load": load,
                    "quality": q, "decode_tps": decode, "prefill_tps": prefill,
                    "peak_vram": peak_vram, "peak_ram": peak_ram,
                    "seconds": round(time.time() - t0, 1), "reasons": reasons}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "label": ncmoe_label, "error": str(e)[:500], "config": cfg_json,
                    "load": load}
        finally:
            self.eng.stop()

    # ------------------------------------------------------------------ context ladder
    def start_context_ladder(self, cfg: engine_mod.ServerConfig, levels: list[int],
                             n_predict: int = 24) -> dict:
        if self.ctx_state.get("active"):
            return {"ok": False, "error": "context ladder already running"}
        if self.state.get("active"):
            return {"ok": False, "error": "optimizer is running"}
        self.ctx_state = {"active": True, "levels": levels, "done": [], "current": None,
                          "started_at": time.time(), "finished_at": None, "message": "loading",
                          "max_stable": None}
        threading.Thread(target=self._run_context_ladder, args=(cfg, levels, n_predict),
                         daemon=True, name="titan-ctx").start()
        return {"ok": True, "levels": levels, "ctx_size": cfg.ctx_size}

    def stop_context_ladder(self) -> dict:
        self.ctx_state["stop_requested"] = True
        return {"ok": True}

    def _run_context_ladder(self, cfg: engine_mod.ServerConfig, levels: list[int],
                            n_predict: int) -> None:
        eid = self.db.new_experiment("context-ladder", "context", json.dumps(cfg.to_dict()))
        try:
            self.ctx_state["message"] = "loading model"
            self._load(cfg)
            base = self.base_url()
            max_stable = 0
            for ctx in levels:
                if self.ctx_state.get("stop_requested"):
                    break
                self.ctx_state["current"] = ctx
                self.ctx_state["message"] = f"ingesting {ctx:,} tokens"
                m = self.needle_test(base, ctx, n_predict=n_predict)
                self.db.add_run(eid, m, cfg.to_dict())
                self.ctx_state["done"].append(m.to_dict())
                ok = bool(m.ok and m.needle_ok)
                if ok:
                    max_stable = ctx
                self.db.event("info" if ok else "error", "context",
                              f"ctx={ctx} prompt={m.prompt_tokens} prefill={m.prefill_tps:.0f} t/s "
                              f"decode={m.decode_tps:.2f} t/s needle={m.needle_ok} {m.error[:120]}")
                json.dump(self.ctx_state["done"], open(
                    os.path.join(engine_mod.DATA_DIR, "context-results.json"), "w"), indent=1)
                if not m.ok:
                    break
            self.ctx_state["max_stable"] = max_stable
            self.state["message"] = f"max stable context: {max_stable:,}"
            self.db.finish_experiment(eid, "completed", f"max_stable={max_stable}")
            if max_stable:
                cfg2 = engine_mod.ServerConfig(**cfg.to_dict())
                cfg2.ctx_size = max_stable
                self.db.save_config(f"context-{max_stable}", "LONG_CONTEXT", cfg2.to_dict(),
                                    0.0, f"context ladder {eid}")
                try:
                    os.makedirs(CONFIG_DIR, exist_ok=True)
                    with open(os.path.join(CONFIG_DIR, "titan-long-context.json"), "w",
                              encoding="utf-8") as f:
                        json.dump({"profile": "LONG_CONTEXT", "measured_context": max_stable,
                                   "server": cfg2.to_dict(), "generated_at": time.time()},
                                  f, indent=2)
                except Exception as e:  # noqa: BLE001
                    self.db.event("error", "context", f"could not write profile: {e}")
        except Exception as e:  # noqa: BLE001
            self.ctx_state["message"] = f"error: {e}"
            self.db.finish_experiment(eid, "error", str(e)[:2000])
        finally:
            self.ctx_state["active"] = False
            self.ctx_state["finished_at"] = time.time()
            self.eng.stop()

    # ------------------------------------------------------------------ driver
    def start_search(self, base_cfg: engine_mod.ServerConfig, ctx: int = 8192,
                     budget_s: float = 5400) -> dict:
        if self.state["active"]:
            return {"ok": False, "error": "experiment already running"}
        self._stop.clear()
        self.state.update({"active": True, "phase": "baseline", "progress": 0.0, "steps": [],
                           "best": None, "message": "starting", "started_at": time.time(),
                           "finished_at": None, "stop_requested": False})
        self._thread = threading.Thread(target=self._run_search, args=(base_cfg, ctx, budget_s),
                                        daemon=True, name="titan-lab")
        self._thread.start()
        return {"ok": True}

    def stop_search(self) -> dict:
        self.state["stop_requested"] = True
        self._stop.set()
        return {"ok": True}

    def _run_search(self, base_cfg: engine_mod.ServerConfig, ctx: int, budget_s: float) -> None:
        t_start = time.time()
        eid = self.db.new_experiment("auto-optimize", "search",
                                     f"context={ctx} baseline={json.dumps(base_cfg.to_dict())}")
        self.state["experiment_id"] = eid
        results: list[dict] = []
        reference = None
        best: dict | None = None
        try:
            stage_a = [c for c in self.candidate_configs(base_cfg) if c[0].startswith("ncmoe=")]
            stage_b = [c for c in self.candidate_configs(base_cfg) if c[0].startswith("moe-cache=")]
            stage_c = [c for c in self.candidate_configs(base_cfg) if c[0].startswith(("hybrid-cache=", "load=", "kv="))]
            stage_d = [c for c in self.candidate_configs(base_cfg) if c[0].startswith(("ubatch=", "threads="))]
            plan = stage_a + stage_b + stage_c + stage_d
            self.state["steps"] = [label for label, _, _ in plan]
            for i, (label, cfg, delta) in enumerate(plan):
                if self.state["stop_requested"] or time.time() - t_start > budget_s:
                    self.state["message"] = "stopped"
                    break
                self.state.update({"phase": label, "progress": i / len(plan),
                                   "message": f"testing {label}"})
                if best and not label.startswith("ncmoe="):
                    use_cfg = engine_mod.ServerConfig(**best["config"])
                else:
                    use_cfg = engine_mod.ServerConfig(**base_cfg.to_dict())
                for k, v in delta.items():
                    setattr(use_cfg, k, v)
                res = self.quick_score(use_cfg, label, ctx=ctx, eid=eid, reference=reference)
                if res.get("ok") and reference is None:
                    reference = res.get("quality")
                results.append(res)
                self.db.event("info", "lab", f"{label}: {'OK' if res.get('ok') else 'REJECT'} "
                                           f"{res.get('decode_tps', 0):.2f} tok/s {res.get('error','')}")
                self.state["steps_done"] = i + 1
                if res.get("ok") and res.get("decode_tps"):
                    if best is None or res["decode_tps"] > best["decode_tps"]:
                        best = res
                        self.state["best"] = {k: res[k] for k in
                                              ("label", "decode_tps", "prefill_tps", "peak_vram")}
                if self.state["stop_requested"]:
                    break
            self.state["progress"] = 1.0
            self.state["phase"] = "finalizing"
            if best:
                self.state["message"] = (f"best: {best['label']} {best['decode_tps']:.2f} tok/s")
                self.db.save_config(best["label"], "performance", best["config"],
                                    best["decode_tps"], f"experiment {eid}")
                self._write_profiles(best, ctx)
            self.db.finish_experiment(eid, "completed" if not self.state["stop_requested"] else "stopped",
                                      json.dumps([{"label": r.get("label"), "ok": r.get("ok"),
                                                   "decode_tps": r.get("decode_tps"),
                                                   "error": r.get("error")} for r in results])[:4000])
        except Exception as e:  # noqa: BLE001
            self.db.finish_experiment(eid, "error", f"{e}\n{traceback.format_exc()[-1200:]}")
            self.state["message"] = f"error: {e}"
            self.db.event("error", "lab", str(e))
        finally:
            self.state.update({"active": False, "finished_at": time.time()})
            try:
                self.eng.stop()
            except Exception:  # noqa: BLE001
                pass

    def _write_profiles(self, best: dict, ctx: int) -> None:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        cfg = dict(best["config"])
        doc = {
            "model": {
                "path": engine_mod.model_path(),
                "architecture": "qwen35moe",
                "name": "Qwen3.5-35B-A3B Q4_K_M (LemonSlice)",
            },
            "gpu": {"backend": "vulkan", "device": "AMD Radeon RX 7800 XT",
                    "memory_limit_mib": 15500},
            "profile": "PERFORMANCE",
            "recommended": True,
            "generated_at": time.time(),
            "source_experiment_metrics": {"decode_tps": best.get("decode_tps"),
                                          "prefill_tps": best.get("prefill_tps"),
                                          "peak_vram_bytes": best.get("peak_vram")},
            "server": cfg,
            "measured_context": ctx,
        }
        with open(os.path.join(CONFIG_DIR, "titan-config.json"), "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=2)

    # ------------------------------------------------------------------ exports
    def export_json(self, limit: int = 2000) -> str:
        return json.dumps({"runs": self.db.rows("runs", limit),
                           "experiments": self.db.rows("experiments", 200),
                           "configs": self.db.rows("configs", 200)}, indent=1)

    def export_csv(self, limit: int = 5000) -> str:
        rows = self.db.rows("runs", limit)
        if not rows:
            return "id,ts,config_id,phase,ctx_target,prompt_tokens,decode_tps,prefill_tps,ttft_ms\n"
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
        return buf.getvalue()
