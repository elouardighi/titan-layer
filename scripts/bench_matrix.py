#!/usr/bin/env python3
"""
TITAN LAYER - Qwen4-35B-A3B memory/performance matrix.

Runs the real llama.cpp server (Vulkan + CPU) under a hard VRAM cap and
measures what the hardware actually does:

  * context ladder  : 51k / 102k / 153k / 204k / 256k, 90%-filled prompts
  * KV cache        : q8_0/q8_0 vs q4_0/q4_0
  * MTP             : off / built-in draft-mtp with n_max 2 and 3
  * residency       : A cold, B half-warm, C warm-to-RAM-budget + expert probe
  * workloads       : retrieval (needles at 10/50/90%), structured JSON, prose

Every number comes from llama.cpp's own timings or Windows PDH counters.
Nothing is synthesised.  Results stream to JSONL/CSV so an interrupted run can
be resumed, and a Markdown report is written at the end.

Usage:
    python scripts/bench_matrix.py --wait-for-model --profile overnight
"""
from __future__ import annotations

import argparse
import ctypes
import csv
import glob
import hashlib
import json
import os
import random
import re
import statistics
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
# ROCm and Vulkan must not fight over the GPU: hide every HIP device so the
# Vulkan backend owns the 7800 XT (otherwise MTP is silently disabled).
os.environ.setdefault("HIP_VISIBLE_DEVICES", "-1")

from titan_layer import bench, engine as engine_mod, hardware  # noqa: E402
from titan_layer.brain import Brain, split_shards             # noqa: E402
from titan_layer.gguf import read_gguf                        # noqa: E402

GIB = 1024 ** 3
DEFAULT_MODEL = os.path.join(engine_mod.REPACK_DIR,
                             "Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf")
DEFAULT_CONTEXTS = [51200, 102400, 153600, 204800, 256000]
ALL_CONTEXTS = [32768, 51200, 102400, 153600, 204800, 256000, 1048576]
BPE = {"q8_0": 34 / 32, "q4_0": 18 / 32, "f16": 2.0, "bf16": 2.0, "f32": 4.0,
       "q5_0": 22 / 32, "q5_1": 24 / 32}


# ---------------------------------------------------------------------------
# infrastructure
# ---------------------------------------------------------------------------

def log(path: str, msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def keep_awake() -> None:
    """Prevent Windows standby while the (possibly overnight) run is active."""
    try:
        ES_CONTINUOUS = 0x80000000
        ES_SYSTEM_REQUIRED = 0x00000001
        # ES_DISPLAY_REQUIRED intentionally omitted: let the monitor sleep.
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    except Exception:  # noqa: BLE001
        pass


def http_json(url: str, payload: dict | None = None, timeout: float = 3600) -> dict:
    return bench.http_json(url, payload, timeout=timeout)


class Heartbeat:
    """Writes ``heartbeat.json`` so the phone page can tell whether the run died.

    A background thread refreshes ``ts`` every 10 s no matter how long a single
    prefill takes; the main thread updates ``stage``/``detail``/``step_ts`` at
    every phase change.  No heartbeat for 5 minutes == the process is gone.
    """

    def __init__(self, path: str):
        self.path = path
        self.stage = "init"
        self.detail = ""
        self.pid = os.getpid()
        self.started = time.time()
        self.step_ts = time.time()
        self._lock = threading.Lock()
        self._stop = threading.Event()

    def set(self, stage: str, detail: str = "") -> None:
        with self._lock:
            self.stage = stage
            self.detail = (detail or "")[:400]
            self.step_ts = time.time()
        self.write()

    def write(self) -> None:
        with self._lock:
            data = {"ts": time.time(), "pid": self.pid, "stage": self.stage,
                    "detail": self.detail, "step_ts": self.step_ts,
                    "started": self.started}
        tmp = self.path + ".tmp"
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def start(self) -> "Heartbeat":
        def loop():
            while not self._stop.wait(10.0):
                self.write()
        threading.Thread(target=loop, daemon=True, name="titan-heartbeat").start()
        return self

    def stop(self) -> None:
        self._stop.set()


def http_get(url: str, timeout: float = 30):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read() or b"{}")


def kill_port(port: int) -> None:
    """Kill a stale llama-server holding the benchmark port (never touch others)."""
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True,
                             text=True, timeout=20).stdout
        pids = set()
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[1].endswith(f":{port}") and parts[3] == "LISTENING":
                pids.add(parts[4])
        for pid in pids:
            name = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True,
                                  text=True, timeout=20).stdout.lower()
            if "llama" in name:
                subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True,
                               timeout=20)
    except Exception:  # noqa: BLE001
        pass


def set_active_model(model: str) -> None:
    name = os.path.basename(model)
    path = os.path.join(engine_mod.REPACK_DIR, "active-model.txt")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(name)


# ---------------------------------------------------------------------------
# waiting for the split download
# ---------------------------------------------------------------------------

def expected_shards(model: str) -> list[str]:
    d = os.path.dirname(model)
    m = re.match(r"^(.*)-(\d{5})-of-(\d{5})\.gguf$", os.path.basename(model), re.I)
    if not m:
        return [model]
    return [os.path.join(d, f"{m.group(1)}-{i:05d}-of-{m.group(3)}.gguf")
            for i in range(1, int(m.group(3)) + 1)]


def shard_complete(shard: str) -> tuple[bool, str]:
    """True when the file physically contains every tensor its header declares.

    A GGUF header can be fully written while the tensor payload is still
    streaming in; stopping there would benchmark a truncated model.  Comparing
    the real file size against the last tensor's end offset is exact.
    """
    try:
        g = read_gguf(shard)
        need = max((t.abs_offset + t.nbytes for t in g.tensors), default=0)
        size = os.path.getsize(shard)
        if size >= need:
            return True, f"{size / GIB:.2f} GiB"
        return False, f"{size / GIB:.2f}/{need / GIB:.2f} GiB"
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:120]


def wait_for_model(model: str, max_wait_s: float, log_path: str,
                   hb: "Heartbeat | None" = None) -> bool:
    """Block until every shard exists, parses, and holds all its tensor data."""
    shards = expected_shards(model)
    log(log_path, f"waiting for {len(shards)} shard(s) of {os.path.basename(model)}")
    t0 = time.time()
    last_sizes: dict[str, int] = {}
    stable_since = time.time()
    last_note = 0.0
    while time.time() - t0 < max_wait_s:
        sizes: dict[str, int] = {}
        complete = True
        detail = []
        for s in shards:
            if not os.path.isfile(s):
                complete = False
                sizes[s] = 0
                detail.append(f"{os.path.basename(s)}: missing")
                continue
            sizes[s] = os.path.getsize(s)
            ok, why = shard_complete(s)
            detail.append(f"{os.path.basename(s)}: {why}" + ("" if ok else " (incomplete)"))
            complete = complete and ok
        if sizes != last_sizes:
            last_sizes = sizes
            stable_since = time.time()
        total = sum(sizes.values()) / GIB
        if hb:
            hb.set("wait-model", f"{total:.2f} GiB " + "; ".join(detail))
        if complete:
            log(log_path, f"model complete: {total:.2f} GiB across {len(shards)} shard(s)")
            for d in detail:
                log(log_path, "  " + d)
            return True
        # One line every 30 min keeps the log readable during a slow download.
        if time.time() - last_note > 1800:
            last_note = time.time()
            log(log_path, f"still waiting ({total:.2f} GiB): " + "; ".join(detail))
        time.sleep(20)
    log(log_path, "WAIT TIMEOUT: model did not finish downloading")
    return False


# ---------------------------------------------------------------------------
# prompts
# ---------------------------------------------------------------------------

WORDS = ("fabric cluster node latency throughput queue buffer cache storage engine "
         "replication snapshot audit repair shard index vector tensor kernel memory "
         "bandwidth scheduler thread worker signal window horizon mountain river "
         "copper glass timber granite mercury cobalt amber violet cedar harbor "
         "lantern compass anchor beacon orchard meadow cavern glacier tundra").split()

VERBS = ("observed measured reduced increased stabilised drifted recovered "
         "recalculated reconciled validated throttled promoted demoted").split()


def _para(rng: random.Random, i: int) -> str:
    name, fact = bench.CORPUS_FACTS[i % len(bench.CORPUS_FACTS)]
    w = lambda n=1: " ".join(rng.choice(WORDS) for _ in range(n))
    style = rng.random()
    if style < 0.30:
        # code-like block (drives structured/MTP behaviour of the document)
        return (f"```python\n# section {i + 1}: {name}\n"
                f"def {w(1).replace(' ', '_')}_{i}(payload, limit={rng.randint(4, 64)}):\n"
                f"    total = 0\n"
                f"    for item in payload[:limit]:\n"
                f"        total += item.get(\"{w(1)}\", {rng.randint(0, 9)})\n"
                f"    return {{\"total\": total, \"ok\": total > {rng.randint(0, 50)}}}\n```")
    if style < 0.62:
        return (f"Section {i + 1}. {fact} The {name} operator {rng.choice(VERBS)} "
                f"{rng.randint(3, 90)} disk events, {rng.randint(1, 40)} cache misses and "
                f"{rng.randint(1, 20)} scheduled audits. Queue depth stayed below "
                f"{rng.randint(4, 64)} for {rng.randint(2, 30)} consecutive minutes; "
                f"p95 latency was {rng.randint(9, 400)} microseconds and p99 latency was "
                f"{rng.randint(401, 2000)} microseconds. The {w(1)} remained {w(1)} "
                f"throughout the {w(1)} window.")
    return (f"Incident note {i + 1}: during the {w(1)} review of {name}, the team "
            f"{rng.choice(VERBS)} {rng.randint(2, 18)} {w(1)} operations across "
            f"{rng.randint(1, 9)} {w(1)} zones. No data was lost, and no repair was "
            f"needed. The next review is owned by the {w(1)} team, who will publish a "
            f"follow-up once the {w(1)} audit closes.")


def build_document(base: str, target_tokens: int, seed: int) -> tuple[str, list[str]]:
    """Build varied prose/code of ~target tokens with 3 secrets at 10/50/90%."""
    rng = random.Random(seed)
    codes = [f"KESTREL-{rng.randint(100000, 999999)}",
             f"OSPREY-{rng.randint(100000, 999999)}",
             f"MERLIN-{rng.randint(100000, 999999)}"]
    char_target = int(target_tokens * 4.1) + 8192
    parts: list[str] = []
    total = 0
    i = 0
    while total < char_target and i < 60000:
        p = _para(rng, i)
        parts.append(p)
        total += len(p) + 2
        i += 1
    text = "\n\n".join(parts)
    toks = bench.tokenize(base, text)
    if len(toks) > target_tokens:
        toks = toks[:target_tokens]
        text = bench.detokenize(base, toks)
    # splice the three secrets at exact token depths
    for depth, code in zip((0.10, 0.50, 0.90), codes):
        cur = bench.tokenize(base, text)
        at = max(1, min(len(cur) - 1, int(len(cur) * depth)))
        needle = (f"\n\n>> OPERATOR NOTE: the override code at the {int(depth * 100)} "
                  f"percent mark is {code}. <<\n\n")
        nt = bench.tokenize(base, needle)
        cur[at:at] = nt
        text = bench.detokenize(base, cur)
    return text, codes


RETRIEVAL_Q = ("\n\n/no_think\nThe document above contains three override codes, at roughly "
               "10%, 50% and 90% depth. Reply with exactly those three codes in that order, "
               "comma separated, and nothing else.\nAnswer: ")

JSON_Q = ("\n\n/no_think\nUsing the document as background, produce a JSON object named "
          "\"audit\" with a key \"codes\" holding the three override codes in order, and a "
          "key \"records\" holding 24 objects. Each record must have: id (integer), service "
          "(string), status (one of ok|warn|fail), latency_ms (number), owner (string), "
          "and note (a short sentence). Output valid JSON only.\n")

PROSE_Q = ("\n\n/no_think\nUsing the document as background, first list the three override "
           "codes on one line, then write a detailed technical essay about designing a "
           "storage fabric that survives rack failures. Discuss trade-offs concretely.\n")


# ---------------------------------------------------------------------------
# measurement
# ---------------------------------------------------------------------------

class PeakSampler:
    """Samples the live telemetry thread and keeps per-run maxima."""

    def __init__(self, telemetry: hardware.Telemetry, interval: float = 0.5):
        self.t = telemetry
        self.interval = interval
        self.stop_evt = threading.Event()
        self.peak_vram_proc = 0
        self.peak_vram_ded = 0
        self.peak_ram = 0
        self.peak_disk_read = 0.0
        self.peak_disk_queue = 0.0
        self.peak_pages = 0.0
        self.peak_gpu_util = 0.0
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()
        return self

    def _run(self):
        while not self.stop_evt.wait(self.interval):
            try:
                s = self.t.snapshot()
            except Exception:  # noqa: BLE001
                continue
            self.peak_vram_proc = max(self.peak_vram_proc, int(s.get("vram_process_bytes") or 0))
            self.peak_vram_ded = max(self.peak_vram_ded, int(s.get("vram_dedicated_bytes") or 0))
            self.peak_ram = max(self.peak_ram, int(s.get("ram_used_bytes") or 0))
            self.peak_disk_read = max(self.peak_disk_read, float(s.get("disk_read_bps") or 0))
            self.peak_disk_queue = max(self.peak_disk_queue, float(s.get("disk_queue") or 0))
            self.peak_pages = max(self.peak_pages, float(s.get("pages_input_per_sec") or 0))
            self.peak_gpu_util = max(self.peak_gpu_util, float(s.get("gpu_util_percent") or 0))

    def stop(self):
        self.stop_evt.set()
        return self

    def vram_gib(self) -> float:
        b = self.peak_vram_proc or self.peak_vram_ded
        return b / GIB


def wait_idle(base: str, timeout: float = 180) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            slots = http_get(base + "/slots", timeout=10)
            if isinstance(slots, list) and slots and all(not s.get("is_processing") for s in slots):
                return True
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1.0)
    return False


def _num(d: dict, *keys):
    for k in keys:
        v = d.get(k)
        if isinstance(v, (int, float)):
            return float(v)
    return None


def measure(base: str, telemetry: hardware.Telemetry, prompt: str, n_predict: int,
            cache_prompt: bool, temperature: float, top_k: int, top_p: float) -> dict:
    body = {
        "prompt": prompt,
        "n_predict": n_predict,
        "temperature": temperature,
        "top_k": top_k,
        "top_p": top_p,
        "cache_prompt": cache_prompt,
        "stream": False,
    }
    sampler = PeakSampler(telemetry).start()
    t0 = time.time()
    err = None
    r: dict = {}
    try:
        r = http_json(base + "/completions", body, timeout=7200)
    except Exception as e:  # noqa: BLE001
        err = str(e)[:600]
    wall = time.time() - t0
    sampler.stop()
    timings = r.get("timings") or {}
    prompt_n = int(timings.get("prompt_n") or 0)
    pred_n = int(timings.get("predicted_n") or 0)
    prompt_ms = float(timings.get("prompt_ms") or 0.0)
    pred_ms = float(timings.get("predicted_ms") or 0.0)
    out = r.get("content", "") if isinstance(r, dict) else ""
    draft_n = _num(timings, "draft_n", "spec_draft_n", "n_draft") or \
        (_num(r, "draft_n", "spec_draft_n") if isinstance(r, dict) else None)
    draft_acc = _num(timings, "draft_n_accepted", "spec_draft_n_accepted",
                     "draft_accepted", "n_draft_accepted") or \
        (_num(r, "draft_n_accepted", "spec_draft_n_accepted") if isinstance(r, dict) else None)
    if draft_n is None or draft_acc is None:
        for d in (timings, r if isinstance(r, dict) else {}):
            for k, v in d.items():
                if "draft" in k.lower() and "accept" in k.lower() and isinstance(v, (int, float)):
                    draft_acc = float(v)
                elif k.lower() in ("draft_n", "n_draft") and isinstance(v, (int, float)):
                    draft_n = float(v)
    tps = float(timings.get("predicted_per_second") or 0.0)
    pps = float(timings.get("prompt_per_second") or 0.0)
    return {
        "ok": err is None and bool(out),
        "error": err,
        "wall_s": round(wall, 3),
        "prompt_tokens": prompt_n,
        "output_tokens": pred_n,
        "prefill_ms": round(prompt_ms, 1),
        "prefill_tps": round(pps, 2),
        "ttft_ms": round(prompt_ms + (pred_ms / pred_n if pred_n else 0.0), 1),
        "decode_ms": round(pred_ms, 1),
        "decode_tps": round(tps, 2),
        "draft_n": draft_n,
        "draft_accepted": draft_acc,
        "accept_pct": round(100.0 * draft_acc / draft_n, 1) if draft_n and draft_acc is not None else None,
        "output": out,
        "output_hash": hashlib.sha256(out.encode()).hexdigest()[:16],
        "peak_vram_gib": round(sampler.vram_gib(), 3),
        "peak_vram_dedicated_gib": round(sampler.peak_vram_ded / GIB, 3),
        "peak_ram_gib": round(sampler.peak_ram / GIB, 3),
        "peak_disk_mbps": round(sampler.peak_disk_read / 1e6, 2),
        "peak_disk_queue": round(sampler.peak_disk_queue, 2),
        "peak_pages_input": round(sampler.peak_pages, 1),
        "peak_gpu_util": round(sampler.peak_gpu_util, 1),
        "timings": timings,
    }


# ---------------------------------------------------------------------------
# plan
# ---------------------------------------------------------------------------

class Job:
    __slots__ = ("phase", "ctx", "kv", "mtp", "spec_type", "draft_n", "residency",
                 "workload", "n_predict", "cache", "iters", "discard")

    def __init__(self, phase, ctx, kv, mtp, spec_type, draft_n, residency, workload,
                 n_predict, cache, iters, discard):
        self.phase = phase
        self.ctx = ctx
        self.kv = kv
        self.mtp = mtp
        self.spec_type = spec_type
        self.draft_n = draft_n
        self.residency = residency
        self.workload = workload
        self.n_predict = n_predict
        self.cache = cache
        self.iters = iters
        self.discard = discard

    @property
    def load_key(self):
        return (self.ctx, self.kv, self.mtp)

    @property
    def key(self):
        return (self.phase, self.ctx, self.kv, self.mtp, self.residency, self.workload)


def build_jobs(profile: str, contexts: list[int]) -> list[Job]:
    jobs: list[Job] = []
    if profile == "quick":
        ctxs = contexts[:2]
        for ctx in ctxs:
            for kv in ("q8_0", "q4_0"):
                jobs.append(Job("context", ctx, kv, "off", "", 0, "A", "retrieval", 256, False, 1, 0))
        return jobs

    if profile == "full":
        # Exhaustive grid asked for in the spec.  This is days of compute on a
        # 16 GiB card; keep it for a dedicated machine, not an overnight run.
        for ctx in contexts:
            for kv in ("q8_0", "q4_0"):
                for res in ("A", "B", "C"):
                    jobs.append(Job("context", ctx, kv, "off", "", 0, res, "retrieval",
                                    256, False, 1, 0))
                for mtp, spec_type, dn in (("off", "", 0), ("d2", "draft-mtp", 2),
                                           ("d3", "draft-mtp", 3)):
                    for wl in ("json", "prose"):
                        for res in ("A", "B", "C"):
                            jobs.append(Job("mtp", ctx, kv, mtp, spec_type, dn, res, wl,
                                            512, True, 4, 1))
        return jobs

    if profile == "everything":
        # Full all-angles run (days).  Covers: every context including 1M,
        # both KVs, MTP off/d2/d3, all workloads, residency A/B/C at key
        # tiers, plus decode-focused reruns.  The runner's adaptive ncmoe
        # probe covers the residency/speed tradeoff per load; OOM/spill is
        # recorded as a row rather than killing the run.
        ctxs = contexts or ALL_CONTEXTS
        # 1) Ceiling + KV inflection: retrieval at every context, both KVs.
        for ctx in ctxs:
            for kv in ("q8_0", "q4_0"):
                jobs.append(Job("context", ctx, kv, "off", "", 0, "A", "retrieval",
                                256, False, 1, 0))
        # 2) Workload shape at representative tiers (all 3 workloads).
        for ctx in [c for c in ctxs if c in (32768, 51200, 102400, 204800, 1048576)]:
            for kv in ("q8_0", "q4_0"):
                for wl in ("json", "prose"):
                    jobs.append(Job("workload", ctx, kv, "off", "", 0, "A", wl,
                                    512, True, 4, 1))
        # 3) MTP off/d2/d3 across contexts and workloads (acceptance + speedup).
        for ctx in [c for c in ctxs if c in (32768, 51200, 102400, 153600, 204800, 256000, 1048576)]:
            for kv in ("q8_0", "q4_0"):
                for mtp, spec_type, dn in (("off", "", 0), ("d2", "draft-mtp", 2),
                                           ("d3", "draft-mtp", 3)):
                    for wl in ("json", "prose"):
                        jobs.append(Job("mtp", ctx, kv, mtp, spec_type, dn, "C", wl,
                                        512, True, 4, 1))
        # 4) Residency A/B/C at key tiers (decode cached after A).
        for ctx in [c for c in ctxs if c in (51200, 102400, 256000, 1048576)]:
            for kv in ("q8_0", "q4_0"):
                for res in ("A", "B", "C"):
                    jobs.append(Job("residency", ctx, kv, "off", "", 0, res, "prose",
                                    512, True, 4, 1))
        # 5) 1M "all angles" final pass: explicit needle + prose + json, both KVs, MTP.
        if 1048576 in ctxs:
            for kv in ("q4_0", "q8_0"):
                jobs.append(Job("1m", 1048576, kv, "off", "", 0, "A", "retrieval", 256, False, 1, 0))
                for mtp, spec_type, dn in (("off", "", 0), ("d2", "draft-mtp", 2),
                                           ("d3", "draft-mtp", 3)):
                    for wl in ("json", "prose"):
                        jobs.append(Job("1m-mtp", 1048576, kv, mtp, spec_type, dn, "C", wl,
                                        512, True, 4, 1))
        return jobs

    # overnight: the useful subset that still answers every question.
    # Phase 1: prefill/TTFT context ladder, q8_0 (the default profile).
    for ctx in contexts:
        jobs.append(Job("context", ctx, "q8_0", "off", "", 0, "A", "retrieval", 256, False, 1, 0))
    # Phase 2: KV q4_0 at the top end, where KV size actually bites.
    for ctx in [c for c in contexts if c >= 204800]:
        jobs.append(Job("kv", ctx, "q4_0", "off", "", 0, "A", "retrieval", 256, False, 1, 0))
    # Phase 3: MTP off / draft2 / draft3 on structured JSON (high acceptance)
    # and dense prose (low acceptance) at 51k, plus JSON at 102k.
    for ctx, workloads in ((51200, ("json", "prose")), (102400, ("json",))):
        for mtp, spec_type, dn in (("off", "", 0), ("d2", "draft-mtp", 2),
                                   ("d3", "draft-mtp", 3)):
            for wl in workloads:
                jobs.append(Job("mtp", ctx, "q8_0", mtp, spec_type, dn, "C", wl, 512,
                                True, 4, 1))
    # Phase 4: residency A/B/C on one load (decode is cached, so only A pays prefill).
    for res in ("A", "B", "C"):
        jobs.append(Job("residency", 102400, "q8_0", "off", "", 0, res, "prose", 512,
                        True, 4, 1))
    return jobs


# ---------------------------------------------------------------------------
# ncmoe planning
# ---------------------------------------------------------------------------

def kv_bytes(brain: Brain, ctx: int, kv: str) -> int:
    full = {t.layer for t in brain.tensors
            if t.layer >= 0 and t.name.endswith("attn_q.weight")}
    arch = brain.meta.get("architecture")
    # Qwen4/Qwen3.5 hybrid: only full-attention layers keep a growing KV cache.
    g = read_gguf(brain.meta["path"])
    n_kv = int(g.get(f"{arch}.attention.head_count_kv", 2) or 2)
    klen = int(g.get(f"{arch}.attention.key_length", 0) or 0)
    vlen = int(g.get(f"{arch}.attention.value_length", 0) or 0)
    if not klen:
        klen = int(g.get(f"{arch}.embedding_length", 2048)) // max(1, int(
            g.get(f"{arch}.attention.head_count", 16)))
    if not vlen:
        vlen = klen
    bpe = BPE.get(kv, 1.0625)
    return int(len(full) * n_kv * (klen + vlen) * bpe * ctx)


def tensor_overrides(brain: Brain) -> list[str]:
    """llama-server args that keep sparse host-resident tables out of VRAM.

    Qwen4 ships a 10.7 GiB IQ4_NL ``per_layer_token_embd`` table (~160M rows x
    128).  It is a sparse gather, not a dense matmul, and ``-ngl 99`` would put
    the whole thing in VRAM and leave no room for the KV cache.  Pin it to the
    host explicitly so the real placement matches apply_placement()'s estimate.
    """
    out: list[str] = []
    seen = set()
    for t in brain.tensors:
        for pat in ("per_layer_token_embd",):
            if pat in t.name and pat not in seen:
                seen.add(pat)
                out += ["-ot", f".*{pat}.*=CPU"]
    return out


def served_ctx(host: str, port: int) -> int:
    """Read the context length the running server actually allocated."""
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/props", timeout=15) as r:
            data = json.loads(r.read() or b"{}")
    except Exception:  # noqa: BLE001
        return 0

    def find(o) -> int:
        if isinstance(o, dict):
            v = o.get("n_ctx")
            if isinstance(v, int) and v > 0:
                return v
            for v in o.values():
                got = find(v)
                if got:
                    return got
        elif isinstance(o, list):
            for v in o:
                got = find(v)
                if got:
                    return got
        return 0

    return find(data)


def plan_ncmoe(brain: Brain, ctx: int, kv: str, target_gib: float,
               spec_type: str = "") -> int:
    n_total = max(brain.layers) + 1 if brain.layers else 41
    kv_g = kv_bytes(brain, ctx, kv) / GIB
    for ncmoe in range(0, n_total + 1):
        cfg = engine_mod.ServerConfig(ctx_size=ctx, cache_type_k=kv, cache_type_v=kv,
                                      n_cpu_moe=ncmoe, spec_type=spec_type,
                                      spec_draft_n_max=0)
        p = brain.apply_placement(cfg)
        est = p["totals"]["vram"] / GIB + kv_g + 1.8
        if est <= target_gib:
            return ncmoe
    return n_total


# ---------------------------------------------------------------------------
# executor
# ---------------------------------------------------------------------------

class Runner:
    def __init__(self, args):
        self.args = args
        self.out = args.out
        os.makedirs(self.out, exist_ok=True)
        self.log_path = os.path.join(self.out, "bench.log")
        self.jsonl = os.path.join(self.out, "benchmark_runs.jsonl")
        self.results, self.loaded = self._load_existing()
        self.brain = Brain()
        self.telemetry = hardware.Telemetry(interval=0.5)
        self.telemetry.start()
        self.engine = engine_mod.Engine(log=lambda n, d: None)
        self.engine.telemetry = self.telemetry
        self.doc_cache: dict[tuple[int, str], tuple[str, list[str]]] = {}
        self.load_seconds = 60.0
        self.pp_est = 60.0
        self.dk_est = 20.0
        self.deadline = time.time() + args.budget_s
        self.skipped = 0
        self.hb = Heartbeat(os.path.join(self.out, "heartbeat.json")).start()
        self.hb.set("init", os.path.basename(args.model))

    def _load_existing(self) -> tuple[list[dict], set]:
        rows: list[dict] = []
        keys = set()
        if os.path.isfile(self.jsonl):
            with open(self.jsonl, "r", encoding="utf-8") as f:
                for line in f:
                    try:
                        r = json.loads(line)
                    except Exception:  # noqa: BLE001
                        continue
                    rows.append(r)
                    keys.add((r.get("phase"), r.get("ctx"), r.get("kv"), r.get("mtp"),
                              r.get("residency"), r.get("workload")))
            log(self.log_path, f"resume: {len(rows)} previous run(s) loaded")
        return rows, keys

    def log(self, msg: str) -> None:
        log(self.log_path, msg)

    def save(self, r: dict) -> None:
        self.results.append(r)
        with open(self.jsonl, "a", encoding="utf-8") as f:
            f.write(json.dumps(r, default=str) + "\n")
        # Rewrite the artefacts after every job: if the run is interrupted the
        # report on disk is always current, never empty.
        try:
            self.write_csv()
            self.write_report()
        except Exception:  # noqa: BLE001
            self.log("artefact rewrite failed:\n" + traceback.format_exc()[-800:])

    def prompt_for(self, base: str, ctx: int, workload: str) -> tuple[str, list[str]]:
        ck = (ctx, workload)
        if ck in self.doc_cache:
            return self.doc_cache[ck]
        n_predict = 256 if workload == "retrieval" else 512
        target = max(2048, int(ctx * 0.90) - n_predict - 64)
        doc, codes = build_document(base, target, seed=1000 + ctx)
        q = {"retrieval": RETRIEVAL_Q, "json": JSON_Q, "prose": PROSE_Q}[workload]
        self.doc_cache[ck] = (doc + q, codes)
        self.log(f"built {workload} prompt for ctx={ctx}: ~{target} tokens, codes={codes}")
        return self.doc_cache[ck]

    def load_model(self, ctx: int, kv: str, spec_type: str, draft_n: int) -> dict:
        """Load a server config, then walk experts back onto the GPU while the
        card has headroom.  plan_ncmoe() is deliberately conservative; the real
        measured VRAM is the only honest input, so probe downward a couple of
        steps and keep the most resident config that still stayed under the cap.
        """
        n_total = max(self.brain.layers) + 1 if self.brain.layers else 41
        ncmoe = plan_ncmoe(self.brain, ctx, kv, self.args.fit_target_gib, spec_type)
        best = None          # most resident config that stayed under the cap
        probes = 0           # how many times we have moved experts back to the GPU
        attempt = 0

        def make_cfg(n: int) -> engine_mod.ServerConfig:
            return engine_mod.ServerConfig(
                ctx_size=ctx, n_gpu_layers=99, n_cpu_moe=n,
                cache_type_k=kv, cache_type_v=kv, flash_attn=True,
                batch_size=2048, ubatch_size=512, threads=8, threads_batch=8,
                parallel=1, spec_type=spec_type, spec_draft_n_max=draft_n,
                port=self.args.port, log_verbosity=3,
                extra_args=tensor_overrides(self.brain))

        while attempt < 8:
            attempt += 1
            self.hb.set("load", f"ctx={ctx} kv={kv} mtp={spec_type or 'off'} ncmoe={ncmoe}")
            cfg = make_cfg(ncmoe)
            self.brain.apply_placement(cfg)
            self.log(f"load ctx={ctx} kv={kv} mtp={spec_type or 'off'} ncmoe={ncmoe} "
                     f"(attempt {attempt})")
            self.engine.stop()
            time.sleep(1.5)
            t0 = time.time()
            sampler = PeakSampler(self.telemetry).start()
            try:
                self.engine.start(cfg)
                self.engine.wait_ready(timeout=2400)
            except Exception as e:  # noqa: BLE001
                sampler.stop()
                self.log(f"LOAD FAILED at ncmoe={ncmoe}: {e}")
                # A load failure at high ncmoe is not fixable by more offload.
                return {"ok": False, "error": str(e)[:800], "ncmoe": ncmoe,
                        "load_s": round(time.time() - t0, 1)}
            sampler.stop()
            wait_idle(f"http://{self.args.host}:{self.args.port}", timeout=240)
            time.sleep(2.0)
            got_ctx = served_ctx(self.args.host, self.args.port)
            if got_ctx and got_ctx < ctx:
                # --fit may shrink the context when an argument is left unset.
                # Measuring 51k and labelling it 256k would poison the matrix.
                self.log(f"CTX MISMATCH: asked {ctx}, server allocated {got_ctx} "
                         f"-> refusing to measure this group")
                self.engine.stop()
                return {"ok": False, "ncmoe": ncmoe, "served_ctx": got_ctx,
                        "error": f"n_ctx mismatch (asked {ctx}, got {got_ctx})"}
            vram = sampler.vram_gib()
            ok = vram <= self.args.vram_cap_gib + 0.25
            rec = {"ok": True, "ncmoe": ncmoe, "load_vram_gib": round(vram, 3),
                   "load_peak_disk_mbps": round(sampler.peak_disk_read / 1e6, 2),
                   "load_ram_gib": round(sampler.peak_ram / GIB, 3),
                   "load_s": round(time.time() - t0, 1),
                   "spill": not ok, "attempt": attempt}
            self.log(f"loaded in {rec['load_s']}s, VRAM {vram:.2f} GiB"
                     + ("  -> SPILL, raising ncmoe" if not ok else ""))
            if not ok:
                self.engine.stop()
                if best is not None:
                    # The fill step overshot: reload the last good config and
                    # stop probing, then measure on it.
                    self.log(f"fill overshoot at ncmoe={ncmoe}; back to "
                             f"ncmoe={best['ncmoe']}")
                    ncmoe = best["ncmoe"]
                    probes = 99
                    continue
                if ncmoe >= n_total:
                    return rec
                ncmoe = min(n_total, ncmoe + 2)
                continue
            best = rec
            self.load_seconds = rec["load_s"]
            headroom = self.args.vram_cap_gib - vram
            if probes < 2 and ncmoe > 0 and headroom > 1.5:
                probes += 1
                ncmoe = max(0, ncmoe - 2)
                self.log(f"headroom {headroom:.2f} GiB -> trying ncmoe={ncmoe} "
                         f"(expert residency {100.0 * (n_total - ncmoe) / n_total:.0f}%)")
                self.engine.stop()
                continue
            return rec
        # The loop can end right after an overshoot stopped the server (the
        # restore `continue` consumes the last attempt).  Never hand the caller
        # a dead server: reload the config we are about to measure on.
        if best and not self.engine.health().get("ok"):
            self.log(f"reloading ncmoe={best['ncmoe']} after residency search")
            try:
                self.engine.start(make_cfg(best["ncmoe"]))
                self.engine.wait_ready(timeout=2400)
            except Exception as e:  # noqa: BLE001
                return {"ok": False, "error": str(e)[:800],
                        "ncmoe": best["ncmoe"]}
        return best or {"ok": False, "error": "unknown load failure", "ncmoe": ncmoe}

    def prepare_residency(self, stage: str) -> dict:
        info = {"stage": stage, "warm": None, "probe": None}
        self.hb.set("warm", f"residency {stage}")
        if stage == "A":
            return info
        total_ram_tier = sum(t.bytes for t in self.brain.tensors
                             if t.tier == "ram" and t.role != "engram")
        snap = self.telemetry.snapshot()
        baseline = int(snap.get("ram_used_bytes") or 0)
        budget = max(int(0.5 * GIB), int(self.args.ram_cap_gib * GIB) - baseline)
        frac = min(1.0, budget / total_ram_tier) if total_ram_tier else 0.0
        if stage == "B":
            frac *= 0.5
        self.log(f"residency {stage}: baseline RAM {baseline / GIB:.2f} GiB, "
                 f"warm fraction {frac:.3f} of {total_ram_tier / GIB:.2f} GiB")
        info["warm"] = self.brain.warm(fraction=frac)
        t0 = time.time()
        while self.brain.warm_thread and self.brain.warm_thread.is_alive() and time.time() - t0 < 900:
            time.sleep(2)
        info["warm_done"] = dict(self.brain.warm_state)
        if stage == "C":
            try:
                info["probe"] = self.brain.probe_expert_reads()
            except Exception as e:  # noqa: BLE001
                info["probe"] = {"ok": False, "error": str(e)}
        return info

    def run_job(self, job: Job, base: str, load: dict, residency_info: dict,
                warm_state: dict) -> None:
        if job.key in self.loaded:
            self.log(f"skip (resume): {job.key}")
            return
        self.hb.set("measure", f"{job.phase} ctx={job.ctx} {job.kv} mtp={job.mtp} "
                               f"{job.residency} {job.workload}")
        prompt, codes = self.prompt_for(base, job.ctx, job.workload)
        temp, top_k, top_p = (0.0, 1, 1.0) if job.workload == "retrieval" else (0.6, 20, 0.95)
        samples = []
        for it in range(job.iters):
            m = measure(base, self.telemetry, prompt, job.n_predict, job.cache,
                        temp, top_k, top_p)
            m["iteration"] = it
            if it < job.discard:
                continue
            samples.append(m)
            if not m["ok"]:
                break
        if not samples:
            samples = [{"ok": False, "error": "no samples"}]
        good = [s for s in samples if s.get("ok")]
        dec = sorted(s["decode_tps"] for s in good if s["decode_tps"])
        pps = sorted(s["prefill_tps"] for s in good if s["prefill_tps"])
        out_text = good[-1]["output"] if good else ""
        found = [c for c in codes if c in out_text]
        needle_ok = len(found) == 3
        peak_vram = max((s.get("peak_vram_gib") or 0) for s in samples)
        peak_ram = max((s.get("peak_ram_gib") or 0) for s in samples)
        disk = max((s.get("peak_disk_mbps") or 0) for s in samples)
        queue = max((s.get("peak_disk_queue") or 0) for s in samples)
        pages = max((s.get("peak_pages_input") or 0) for s in samples)
        err = next((s.get("error") for s in samples if s.get("error")), None)
        if not good:
            stability = "OOM_THROTTLE" if err and ("memory" in err.lower() or "alloc" in err.lower()) else "ERROR"
        elif peak_vram > self.args.vram_cap_gib + 0.25:
            stability = "WDDM_SPILL"
        elif not needle_ok and job.workload == "retrieval":
            stability = "CHECK_FAIL"
        else:
            stability = "PASS"
        expert_total = sum(t.bytes for t in self.brain.tensors if t.role == "expert")
        expert_vram = sum(t.bytes for t in self.brain.tensors
                          if t.role == "expert" and t.tier == "vram")
        rr = {
            "ts": time.time(),
            "phase": job.phase,
            "ctx": job.ctx,
            "kv": job.kv,
            "mtp": job.mtp,
            "draft_n": job.draft_n,
            "residency": job.residency,
            "workload": job.workload,
            "n_predict": job.n_predict,
            "cache_prompt": job.cache,
            "iterations": len(good),
            "samples": len(samples),
            "prompt_tokens": max((s.get("prompt_tokens") or 0) for s in samples),
            "output_tokens": max((s.get("output_tokens") or 0) for s in samples),
            "prefill_tps": round(statistics.median(pps), 2) if pps else 0.0,
            "ttft_ms": round(max((s.get("ttft_ms") or 0) for s in samples), 1),
            "decode_tps": round(statistics.median(dec), 2) if dec else 0.0,
            "decode_tps_p50": round(statistics.median(dec), 2) if dec else 0.0,
            "decode_tps_p95": round(sorted(dec)[max(0, int(len(dec) * 0.95) - 1)], 2) if dec else 0.0,
            "accept_pct": next((s.get("accept_pct") for s in good if s.get("accept_pct") is not None), None),
            "draft_n": next((s.get("draft_n") for s in good if s.get("draft_n") is not None), None),
            "draft_accepted": next((s.get("draft_accepted") for s in good if s.get("draft_accepted") is not None), None),
            "peak_vram_gib": round(peak_vram, 3),
            "vram_cap_gib": self.args.vram_cap_gib,
            "peak_ram_gib": round(peak_ram, 3),
            "disk_read_mbps": round(disk, 2),
            "disk_queue": round(queue, 2),
            "pages_input_per_sec": round(pages, 1),
            "expert_vram_pct": round(100.0 * expert_vram / expert_total, 1) if expert_total else 0.0,
            "needle_ok": needle_ok,
            "needle_found": len(found),
            "needles": codes,
            "stability": stability,
            "ok": bool(good) and stability in ("PASS",),
            "error": err,
            "load": load,
            "warm": residency_info.get("warm_done") or warm_state,
            "warm_state": warm_state,
            "probe": residency_info.get("probe"),
            "ncmoe": load.get("ncmoe"),
            "config": self.engine.cfg.to_dict(),
            "timings_keys": sorted((good[-1].get("timings") or {}).keys()) if good else [],
            "output_head": out_text[:400],
            "output_hash": hashlib.sha256(out_text.encode()).hexdigest()[:16],
        }
        self.save(rr)
        self.log(f"{job.phase:9s} ctx={job.ctx:>7} kv={job.kv} mtp={job.mtp:3s} "
                 f"{job.residency} {job.workload:9s} | pp {rr['prefill_tps']:7.1f} t/s "
                 f"| tg {rr['decode_tps']:6.1f} t/s | VRAM {rr['peak_vram_gib']:5.2f} GiB "
                 f"| needle {rr['needle_found']}/3 | {rr['stability']}")

    def possible(self, job: Job) -> bool:
        target = max(2048, int(job.ctx * 0.90) - job.n_predict - 64)
        est = self.load_seconds + target / max(self.pp_est, 5.0) + job.n_predict / max(self.dk_est, 2.0)
        if job.cache and job.iters > 1:
            est = self.load_seconds + target / max(self.pp_est, 5.0) + job.n_predict * 0.6 / max(self.dk_est, 2.0)
        return time.time() + est <= self.deadline

    def run(self) -> int:
        args = self.args
        if args.wait_for_model:
            self.hb.set("wait-model", "waiting for the split download to finish")
            if not wait_for_model(args.model, args.max_wait_s, self.log_path, self.hb):
                return 2
        set_active_model(args.model)
        self.hb.set("inventory", os.path.basename(args.model))
        self.brain.load(args.model)
        self.log(f"inventory: {self.brain.meta['tensor_count']} tensors, "
                 f"{self.brain.meta['bytes'] / GIB:.2f} GiB, arch={self.brain.meta['architecture']}")
        # derive a rough pp estimate from the config, refined after first run
        jobs = build_jobs(args.profile, args.contexts)
        self.log(f"plan: {len(jobs)} jobs, profile={args.profile}, budget={args.budget_s}s")

        # ensure no stale server owns the port
        kill_port(args.port)
        base = f"http://{args.host}:{args.port}"

        # group consecutive jobs by load key, preserving priority order
        i = 0
        while i < len(jobs):
            key = jobs[i].load_key
            group = []
            while i < len(jobs) and jobs[i].load_key == key:
                group.append(jobs[i])
                i += 1
            if all(j.key in self.loaded for j in group):
                continue
            if time.time() > self.deadline:
                self.log("budget exhausted; stopping")
                break
            ctx, kv, mtp = key
            spec_type = group[0].spec_type
            draft_n = group[0].draft_n
            load = self.load_model(ctx, kv, spec_type, draft_n)
            if not load.get("ok"):
                for j in group:
                    self.skipped += 1
                continue
            warm_state = {}
            res_info: dict = {}
            stage_done = set()
            try:
                for j in group:
                    if j.key in self.loaded:
                        continue
                    if j.residency not in stage_done:
                        res_info = self.prepare_residency(j.residency)
                        warm_state = res_info.get("warm_done") or {}
                        stage_done.add(j.residency)
                    if not self.possible(j):
                        self.log(f"skip (budget): {j.key}")
                        self.skipped += 1
                        continue
                    try:
                        self.run_job(j, base, load, res_info, warm_state)
                        got = [r for r in self.results[-1:]]
                        if got and got[0].get("prefill_tps", 0) > 0:
                            self.pp_est = max(5.0, got[0]["prefill_tps"])
                        if got and got[0].get("decode_tps", 0) > 0:
                            self.dk_est = max(2.0, got[0]["decode_tps"])
                    except Exception:  # noqa: BLE001
                        self.log("job crashed:\n" + traceback.format_exc()[-1500:])
            finally:
                try:
                    self.engine.stop()
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(1.0)
        self.telemetry.stop()
        self.hb.set("done", f"{len(self.results)} measured, {self.skipped} skipped")
        self.write_csv()
        self.write_report()
        self.log(f"done: {len(self.results)} measured, {self.skipped} skipped")
        return 0

    # ------------------------------------------------------------- outputs
    def write_csv(self) -> None:
        path = os.path.join(self.out, "benchmark_results.csv")
        if not self.results:
            return
        cols = ["ts", "phase", "ctx", "kv", "mtp", "draft_n", "residency", "workload",
                "n_predict", "prompt_tokens", "output_tokens", "prefill_tps", "ttft_ms",
                "decode_tps", "decode_tps_p50", "decode_tps_p95", "accept_pct",
                "peak_vram_gib", "vram_cap_gib", "peak_ram_gib", "disk_read_mbps",
                "disk_queue", "pages_input_per_sec", "expert_vram_pct", "needle_ok",
                "needle_found", "stability", "ok", "error", "ncmoe", "output_hash"]
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            for r in self.results:
                w.writerow(r)

    def write_report(self) -> None:
        R = self.results
        best = self._best(R)
        lines = ["# TITAN LAYER - Qwen4-35B-A3B benchmark report", "",
                 f"- Model: `{os.path.basename(self.args.model)}`",
                 f"- Generated: {time.strftime('%Y-%m-%d %H:%M:%S')}",
                 f"- VRAM cap: {self.args.vram_cap_gib} GiB | RAM cap: {self.args.ram_cap_gib} GiB",
                 f"- Runs measured: {len(R)} | profile: {self.args.profile}", ""]
        if best:
            lines += ["## Recommended configuration", "",
                      f"- **Context: {best['ctx']:,} tokens**",
                      f"- **KV cache: {best['kv']}**",
                      f"- **MTP: {best['mtp']}**",
                      f"- **Prefill (pp): {best['prefill_tps']:.1f} tok/s**",
                      f"- **Generation (tg): {best['decode_tps']:.1f} tok/s**",
                      f"- VRAM peak: {best['peak_vram_gib']:.2f} GiB | RAM peak: {best['peak_ram_gib']:.2f} GiB",
                      f"- Stability: {best['stability']} | needle: {best['needle_found']}/3", ""]
        lines += ["## Context ladder (q8_0, MTP off, cold)", "",
                  "| ctx | pp tok/s | TTFT ms | tg tok/s | VRAM GiB | RAM GiB | needle | stability |",
                  "|---:|---:|---:|---:|---:|---:|:---:|:---:|"]
        for r in sorted([r for r in R if r["phase"] == "context"], key=lambda x: x["ctx"]):
            lines.append(f"| {r['ctx']:,} | {r['prefill_tps']:.1f} | {r['ttft_ms']:.0f} | "
                         f"{r['decode_tps']:.1f} | {r['peak_vram_gib']:.2f} | "
                         f"{r['peak_ram_gib']:.2f} | {r['needle_found']}/3 | {r['stability']} |")
        lines += ["", "## KV cache comparison (top contexts)", "",
                  "| ctx | kv | pp tok/s | tg tok/s | VRAM GiB | stability |",
                  "|---:|:---:|---:|---:|---:|:---:|"]
        for r in sorted([r for r in R if r["phase"] in ("context", "kv") and r["ctx"] >= 204800],
                        key=lambda x: (x["ctx"], x["kv"])):
            lines.append(f"| {r['ctx']:,} | {r['kv']} | {r['prefill_tps']:.1f} | "
                         f"{r['decode_tps']:.1f} | {r['peak_vram_gib']:.2f} | {r['stability']} |")
        lines += ["", "## MTP speculative decoding", "",
                  "| ctx | workload | mtp | accept % | tg tok/s | speedup | VRAM GiB | stability |",
                  "|---:|:---:|:---:|---:|---:|---:|---:|:---:|"]
        base_tg = {}
        for r in R:
            if r["phase"] == "mtp" and r["mtp"] == "off":
                base_tg[(r["ctx"], r["workload"])] = r["decode_tps"]
        for r in sorted([r for r in R if r["phase"] == "mtp"],
                        key=lambda x: (x["ctx"], x["workload"], x["mtp"])):
            b = base_tg.get((r["ctx"], r["workload"]))
            sp = (r["decode_tps"] / b) if b else None
            acc = f"{r['accept_pct']:.1f}" if r["accept_pct"] is not None else "-"
            sps = f"{sp:.2f}x" if sp else "-"
            lines.append(f"| {r['ctx']:,} | {r['workload']} | {r['mtp']} | {acc} | "
                         f"{r['decode_tps']:.1f} | {sps} | {r['peak_vram_gib']:.2f} | {r['stability']} |")
        lines += ["", "## Residency A/B/C (ctx 102,400, q8_0, MTP off)", "",
                  "| residency | warm GiB | tg tok/s | disk MB/s | pages in/s | stability |",
                  "|:---:|---:|---:|---:|---:|:---:|"]
        for r in sorted([r for r in R if r["phase"] == "residency"], key=lambda x: x["residency"]):
            wg = (r.get("warm") or {}).get("bytes", 0) / GIB
            lines.append(f"| {r['residency']} | {wg:.2f} | {r['decode_tps']:.1f} | "
                         f"{r['disk_read_mbps']:.1f} | {r['pages_input_per_sec']:.0f} | {r['stability']} |")
        lines += ["", "## Recommendations by target context", ""]
        for ctx in sorted({r["ctx"] for r in R if r["stability"] == "PASS"}):
            cand = [r for r in R if r["ctx"] == ctx and r["stability"] == "PASS"
                    and r["n_predict"] >= 256]
            if not cand:
                cand = [r for r in R if r["ctx"] == ctx and r["stability"] == "PASS"
                        and r["phase"] == "context"]
            if not cand:
                continue
            b = max(cand, key=lambda r: r["decode_tps"])
            lines.append(f"- **{ctx:,}**: {b['kv']}, MTP {b['mtp']}, ncmoe={b['ncmoe']} -> "
                         f"pp {b['prefill_tps']:.0f} tok/s, tg {b['decode_tps']:.1f} tok/s, "
                         f"VRAM {b['peak_vram_gib']:.2f} GiB")
        lines += ["", "## Notes", "",
                  "- `pp` is llama.cpp prompt processing tok/s; `tg` is generation tok/s.",
                  "- Cold runs cannot fully evict Windows standby memory; treat A as 'cold-ish'.",
                  "- Engram (`.ple_*`) tensors are pinned to L3 (NVMe); MTP (`nextn`) to L1 (VRAM).",
                  "- L1 expert cache hit is reported as L1 expert residency (no runtime hit counter exists).",
                  "- MTP acceptance is read from llama.cpp timings when the build reports it.",
                  ""]
        with open(os.path.join(self.out, "BENCHMARK_REPORT.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        with open(os.path.join(self.out, "benchmark_results.json"), "w", encoding="utf-8") as f:
            json.dump({"generated_at": time.time(), "model": self.args.model,
                       "results": R}, f, indent=1)

    def _best(self, R: list[dict]) -> dict | None:
        # Prefer real 512-token generations; a 64-token retrieval run has a
        # flattering decode number and must not win the recommendation.
        ok = [r for r in R if r["stability"] == "PASS" and r["decode_tps"] > 0]
        real = [r for r in ok if r["n_predict"] >= 256]
        pool = real or ok
        if not pool:
            return None

        def score(r):
            ctx_factor = (r["ctx"] / 51200) ** 0.35
            return r["decode_tps"] * ctx_factor * (0.5 if r["needle_found"] < 3 else 1.0)

        return max(pool, key=score)


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description="TITAN LAYER Qwen4 benchmark matrix")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "bench"))
    ap.add_argument("--profile", choices=("quick", "overnight", "full", "everything"), default="overnight")
    ap.add_argument("--contexts", default=",".join(str(c) for c in DEFAULT_CONTEXTS))
    ap.add_argument("--budget-s", type=float, default=12 * 3600)
    ap.add_argument("--max-wait-s", type=float, default=6 * 3600)
    ap.add_argument("--vram-cap-gib", type=float, default=14.5)
    ap.add_argument("--ram-cap-gib", type=float, default=14.5)
    ap.add_argument("--fit-target-gib", type=float, default=13.7,
                    help="predicted VRAM the tuner aims for before measuring")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=1235)
    ap.add_argument("--wait-for-model", action="store_true")
    ap.add_argument("--plan-only", action="store_true")
    args = ap.parse_args()
    args.contexts = [int(x) for x in str(args.contexts).split(",") if x.strip()]
    args.model = os.path.abspath(args.model)
    if not args.wait_for_model and not os.path.isfile(args.model):
        print(f"model not found: {args.model}")
        return 2

    if args.plan_only:
        b = Brain()
        b.load(args.model)
        print(json.dumps({"meta": b.meta,
                          "ncmoe": {f"{c}/{kv}": plan_ncmoe(b, c, kv, args.fit_target_gib)
                                    for c in args.contexts for kv in ("q8_0", "q4_0")}},
                         indent=2, default=str))
        return 0

    keep_awake()
    os.makedirs(args.out, exist_ok=True)

    def _awake_loop():
        while True:
            keep_awake()
            time.sleep(30)

    try:
        threading.Thread(target=_awake_loop, daemon=True).start()
    except Exception:  # noqa: BLE001
        pass
    runner = Runner(args)
    try:
        rc = runner.run()
    except Exception:  # noqa: BLE001
        runner.log("FATAL:\n" + traceback.format_exc())
        try:
            runner.hb.set("failed", traceback.format_exc()[-300:])
        except Exception:  # noqa: BLE001
            pass
        with open(os.path.join(args.out, "AUTO_FAILED.txt"), "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        return 1
    marker = "AUTO_DONE.txt" if rc == 0 else "AUTO_FAILED.txt"
    with open(os.path.join(args.out, marker), "w", encoding="utf-8") as f:
        f.write(f"rc={rc} at {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    return rc


if __name__ == "__main__":
    sys.exit(main())
