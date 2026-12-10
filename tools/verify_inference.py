"""
End-to-end inference verification against a running TITAN gateway.

Checks:
  1. greedy determinism - the same prompt twice must give identical tokens;
  2. numerical stability - mean token logprob of a fixed continuation;
  3. long-context retrieval - a secret planted at the start of a 16K prompt;
  4. degenerate-output detection - repetition / emptiness;
  5. streaming parity - streamed text equals the non-streamed text.

Exit code 0 means every check passed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from titan_layer import bench  # noqa: E402


def stream_text(base: str, prompt: str, n_predict: int = 24) -> str:
    body = json.dumps({"prompt": prompt, "n_predict": n_predict, "temperature": 0.0,
                       "top_k": 1, "stream": True}).encode()
    req = urllib.request.Request(base + "/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    out = []
    with urllib.request.urlopen(req, timeout=1800) as r:
        for raw in r:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                obj = json.loads(data)
                out.append(obj.get("content") or obj.get("choices", [{}])[0].get("text", ""))
            except Exception:  # noqa: BLE001
                pass
    return "".join(out)


def repetition_score(text: str) -> float:
    words = text.split()
    if len(words) < 8:
        return 0.0
    trigrams = [" ".join(words[i:i + 3]) for i in range(len(words) - 2)]
    return 1.0 - len(set(trigrams)) / len(trigrams)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:1235")
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args()
    base = args.base
    if not bench.wait_health(base, timeout=30):
        print(f"engine is not ready at {base}")
        return 2

    results = {}
    checks = []

    def check(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))

    prompt = "Write one sentence that explains what a mixture-of-experts layer does."
    a = bench.complete(base, prompt, n_predict=32)
    b = bench.complete(base, prompt, n_predict=32)
    ta, tb = a.get("content", ""), b.get("content", "")
    results["greedy"] = {"text": ta, "hash": hashlib.sha256(ta.encode()).hexdigest()[:16],
                         "tokens": a.get("timings", {}).get("predicted_n"),
                         "tps": a.get("timings", {}).get("predicted_per_second")}
    check("greedy decoding is deterministic", ta == tb and bool(ta))

    q = bench.http_json(base + "/completions", {
        "prompt": "A write-ahead log guarantees crash recovery because",
        "n_predict": 16, "temperature": 0.0, "top_k": 1, "n_probs": 1, "stream": False})
    lps = [t.get("logprob") for t in (q.get("completion_probabilities") or []) if t.get("logprob") is not None]
    mean_lp = sum(lps) / len(lps) if lps else None
    results["mean_logprob"] = mean_lp
    results["logprob_text"] = q.get("content")
    check("logits are finite and confident on a factual continuation",
          mean_lp is not None and mean_lp < -0.1 and mean_lp > -6.0, f"mean logprob {mean_lp}")

    text = ta
    rep = repetition_score(text)
    results["repetition_score"] = rep
    check("output is not degenerate", bool(text.strip()) and rep < 0.85, f"trigram repetition {rep:.2f}")

    streamed = stream_text(base, prompt, 32)
    results["stream_text"] = streamed
    check("streaming matches non-streaming", streamed.strip() == ta.strip(),
          f"{len(streamed)} vs {len(ta)} chars")

    t0 = time.time()
    long_prompt, secret, ntok = bench.build_long_prompt(base, 16384)
    m = bench.measure_completion(base, _NullTelemetry(), long_prompt + bench.QUESTION, 24,
                                 "verify", "context", ctx_target=16384, needle=secret)
    results["context"] = m.to_dict() | {"secret": secret, "prompt_tokens_measured": ntok}
    check("16K prompt ingested", m.prompt_tokens > 15000, f"{m.prompt_tokens} tokens")
    check("secret from the earliest context is retrievable", bool(m.needle_ok),
          f"answer: {(m.output or '').strip()[:80]!r}")
    check("long-context decode produced tokens", m.generated_tokens > 0 and m.decode_tps > 0,
          f"{m.decode_tps:.2f} tok/s")

    passed = all(c["ok"] for c in checks)
    print(f"\nALL CHECKS PASSED: {passed}  ({time.time()-t0:.0f}s for the context stage)")
    payload = {"checks": checks, "passed": passed, "results": results,
               "timestamp": time.time()}
    out = args.json_out or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                        "data", "inference-verification.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=1, default=str)
    print("report ->", out)
    return 0 if passed else 1


class _NullTelemetry:
    def snapshot(self):
        return {"vram_process_bytes": 0, "vram_dedicated_bytes": 0, "ram_used_bytes": 0,
                "disk_read_bps": 0.0}


if __name__ == "__main__":
    sys.exit(main())
