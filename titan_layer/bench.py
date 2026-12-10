"""
Measured benchmark primitives.  Every number produced here comes from
llama.cpp's own reported timings or from Windows performance counters; nothing
is synthesised.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from . import hardware


class HttpError(RuntimeError):
    def __init__(self, status: int, body: str):
        super().__init__(f"HTTP {status}: {body[:400]}")
        self.status = status
        self.body = body


def http_json(url: str, payload: dict | None = None, timeout: float = 600) -> dict:
    data = None
    headers = {"Content-Type": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers=headers,
                                 method="POST" if payload is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise HttpError(e.code, e.read().decode("utf-8", "replace")) from e


def wait_health(base: str, timeout: float = 600) -> bool:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(base + "/health", timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.4)
    return False


def tokenize(base: str, text: str) -> list[int]:
    return http_json(base + "/tokenize", {"content": text}).get("tokens", [])


def detokenize(base: str, tokens: list[int]) -> str:
    return http_json(base + "/detokenize", {"tokens": tokens}).get("content", "")


def complete(base: str, prompt: str, n_predict: int = 64, temperature: float = 0.0,
             top_k: int = 1, top_p: float = 1.0, cache_prompt: bool = False,
             timeout: float = 1800) -> dict:
    """Raw completion with llama.cpp timings (prefill and decode separated)."""
    body = {
        "prompt": prompt,
        "n_predict": n_predict,
        "temperature": temperature,
        "top_k": top_k,
        "top_p": top_p,
        "cache_prompt": cache_prompt,
        "stream": False,
    }
    t0 = time.time()
    r = http_json(base + "/completions", body, timeout=timeout)
    wall = time.time() - t0
    r["_wall_s"] = wall
    return r


def chat(base: str, messages: list[dict], max_tokens: int = 64, temperature: float = 0.0,
         timeout: float = 1800) -> dict:
    body = {"messages": messages, "max_tokens": max_tokens, "temperature": temperature,
            "stream": False}
    return http_json(base + "/v1/chat/completions", body, timeout=timeout)


# ---------------------------------------------------------------------------
# realistic prompt construction
# ---------------------------------------------------------------------------

CORPUS_FACTS = [
    ("Alpha-7", "The Alpha-7 maintenance window is scheduled for the second Tuesday of every month and lasts ninety minutes."),
    ("Bravo-2", "Cluster Bravo-2 replicates its write-ahead log to three nodes in different racks to survive a rack failure."),
    ("Charlie-9", "The Charlie-9 ingest pipeline buffers telemetry in a ring buffer of 120 seconds before flushing to cold storage."),
    ("Delta-4", "Delta-4 uses a Bloom filter with a false-positive rate of one percent to skip unnecessary disk reads."),
    ("Echo-1", "Echo-1 caps concurrent repair jobs at four so that background rebuilds never starve foreground traffic."),
    ("Foxtrot-6", "Foxtrot-6 rotates its encryption keys every thirty days and keeps the previous key for thirty more."),
    ("Golf-3", "Golf-3 is the canary deployment ring; it receives five percent of traffic for at least two hours before promotion."),
    ("Hotel-8", "Hotel-8 compresses snapshots with zstd level nine, trading CPU time for a thirty percent reduction in bytes written."),
]


def build_long_prompt(base: str, target_tokens: int, seed: int = 1234,
                      needle_at_start: bool = True) -> tuple[str, str, int]:
    """
    Build a varied, documentation-like prompt of roughly `target_tokens`.

    A unique secret is planted at the very beginning (and only there) so that a
    later question proves whether the earliest context survived.
    """
    rng = random.Random(seed)
    secret = f"KESTREL-{rng.randint(100000, 999999)}"
    head = (f"Maintenance log for the TITAN storage fabric.\n"
            f"The emergency shutdown override code is {secret}. "
            f"Record it once and do not repeat it.\n\n")
    # over-generate with a character estimate, then trim with the model's own
    # tokenizer so the final prompt is exactly the requested size
    char_target = int(target_tokens * 4.2) + 4096
    paragraphs = []
    i = 0
    total = len(head)
    while total < char_target and i < 40000:
        name, fact = CORPUS_FACTS[i % len(CORPUS_FACTS)]
        chunk = []
        for _ in range(rng.randint(2, 4)):
            chunk.append(
                f"Section {i + 1}: operator notes. {fact} During the shift the on-call engineer "
                f"observed {rng.randint(3, 90)} disk events, {rng.randint(1, 40)} cache misses and "
                f"{rng.randint(1, 20)} scheduled audits. The queue depth stayed below "
                f"{rng.randint(4, 64)} for {rng.randint(2, 30)} consecutive minutes, and the "
                f"p95 latency remained at {rng.randint(9, 400)} microseconds while the p99 latency "
                f"was {rng.randint(401, 2000)} microseconds. No data was lost and no repair was "
                f"needed. The next review for {name} is owned by the platform team, who will "
                f"publish a follow-up note once the audit closes.")
        para = "\n".join(chunk)
        paragraphs.append(para)
        total += len(para) + 2
        i += 1
    text = head + "\n\n".join(paragraphs)
    toks = tokenize(base, text)
    if len(toks) > target_tokens:
        keep = max(16, target_tokens - 16)
        toks = toks[:keep]
        text = detokenize(base, toks)
    return text, secret, len(tokenize(base, text))


QUESTION = ("\n\nAnswer with a single line.\n"
            "Question: The maintenance log mentioned an emergency shutdown override code near the "
            "beginning. What was it? Reply with the code only.\nAnswer:")


# ---------------------------------------------------------------------------
# measurements
# ---------------------------------------------------------------------------

@dataclass
class RunMeasurement:
    config_id: str
    phase: str
    ctx_target: int = 0
    prompt_tokens: int = 0
    generated_tokens: int = 0
    prefill_tps: float = 0.0
    decode_tps: float = 0.0
    ttft_ms: float = 0.0
    total_s: float = 0.0
    peak_vram: int = 0
    peak_ram_used: int = 0
    peak_disk_read_bps: float = 0.0
    kv_mib: float = 0.0
    nvme_read_bytes: int = 0
    cache_hit_rate: float = 1.0
    output: str = ""
    output_hash: str = ""
    needle_ok: bool | None = None
    ok: bool = True
    error: str = ""
    ts: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return self.__dict__.copy()


class Sampler:
    """Collects peak resource usage from the live telemetry thread."""

    def __init__(self, telemetry: hardware.Telemetry, interval: float = 0.25):
        self.t = telemetry
        self.interval = interval
        self.stop_evt = threading.Event()
        self.peak_vram = 0
        self.peak_ram = 0
        self.peak_disk = 0.0
        self.first_read_bytes = None
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        s = self.t.snapshot()
        self.first_read_bytes = s["disk_read_bps"]
        self._thread.start()
        return self

    def _run(self):
        while not self.stop_evt.wait(self.interval):
            s = self.t.snapshot()
            self.peak_vram = max(self.peak_vram, s["vram_process_bytes"] or s["vram_dedicated_bytes"])
            self.peak_ram = max(self.peak_ram, s["ram_used_bytes"])
            self.peak_disk = max(self.peak_disk, s["disk_read_bps"])

    def stop(self):
        self.stop_evt.set()
        return self


def measure_completion(base: str, telemetry: hardware.Telemetry, prompt: str,
                       n_predict: int, config_id: str, phase: str, ctx_target: int = 0,
                       needle: str | None = None) -> RunMeasurement:
    m = RunMeasurement(config_id=config_id, phase=phase, ctx_target=ctx_target)
    sampler = Sampler(telemetry).start()
    try:
        r = complete(base, prompt, n_predict=n_predict, cache_prompt=False)
        t = r.get("timings", {})
        m.prompt_tokens = int(t.get("prompt_n", 0))
        m.generated_tokens = int(t.get("predicted_n", 0))
        m.prefill_tps = float(t.get("prompt_per_second", 0.0))
        m.decode_tps = float(t.get("predicted_per_second", 0.0))
        m.total_s = float(r.get("_wall_s", 0.0))
        m.ttft_ms = float(t.get("prompt_ms", 0.0))
        m.output = r.get("content", "")
        m.output_hash = hashlib.sha256(m.output.encode()).hexdigest()[:16]
        if needle:
            m.needle_ok = needle in m.output
    except Exception as e:  # noqa: BLE001
        m.ok = False
        m.error = str(e)[:500]
    finally:
        sampler.stop()
        m.peak_vram = sampler.peak_vram
        m.peak_ram_used = sampler.peak_ram
        m.peak_disk_read_bps = sampler.peak_disk
    return m
