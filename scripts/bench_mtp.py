#!/usr/bin/env python3
"""
MTP Benchmark Suite for Qwen3.5-35B-A3B
Tests MTP speculative decoding performance across different draft-n-max values
"""

import json
import urllib.request
import time
import sys
import os

BASE_URL = "http://127.0.0.1:1235"

# Test prompts for agentic/coding workloads
COOKING_PROMPT = """
You are a cooking assistant. Generate a JSON response with this structure:
{
  "recipe": "string",
  "ingredients": ["string"],
  "steps": ["string"],
  "prep_time_minutes": number
}
Provide a complete recipe for a savory dish.
"""

CODING_PROMPT = """
Write a Python function that parses a JSONL file and returns statistics:
- Total lines
- Valid JSON lines
- Invalid JSON lines
- Average key count per line
Include docstring and error handling.
"""

LONG_CONTEXT_PROMPT = """
Here is a long context (repeated for testing):
""" + " ".join(["The quick brown fox jumps over the lazy dog."] * 500) + """
Summarize the main theme in exactly one sentence.
"""

def make_request(prompt, max_tokens=128, spec_draft_n_max=2):
    """Make a chat completion request with MTP settings."""
    payload = {
        "model": "qwen3.5-35b-a3b-titan",
        "messages": [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": prompt}
        ],
        "stream": False,
        "max_tokens": max_tokens,
        "temperature": 0.6,
        "top_p": 0.95,
        "top_k": 20,
        "chat_template_kwargs": {"enable_thinking": False}
    }
    
    req = urllib.request.Request(
        f"{BASE_URL}/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}
    )
    
    try:
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=300) as r:
            result = json.loads(r.read().decode())
        elapsed = time.time() - t0
        
        timings = result.get("timings", {})
        usage = result.get("usage", {})
        mtp_info = result.get("mtp", {})
        
        return {
            "success": True,
            "elapsed_s": elapsed,
            "prompt_tokens": usage.get("prompt_tokens", 0),
            "completion_tokens": usage.get("completion_tokens", 0),
            "prefill_tps": timings.get("prompt_per_second", 0),
            "decode_tps": timings.get("predicted_per_second", 0),
            "ttft_s": timings.get("prompt_ms", 0) / 1000,
            "mtp_draft_n_max": spec_draft_n_max,
            "mtp_accepted": mtp_info.get("accepted_n", 0),
            "mtp_rate": mtp_info.get("accepted_n", 0) / max(1, usage.get("completion_tokens", 1)),
            "error": None
        }
    except Exception as e:
        return {
            "success": False,
            "elapsed_s": time.time() - t0 if 't0' in dir() else 0,
            "error": str(e)
        }

def check_mtp_support():
    """Check if llama-server has MTP enabled."""
    try:
        with urllib.request.urlopen(f"{BASE_URL}/slots", timeout=10) as r:
            slots = json.loads(r.read().decode())
            if isinstance(slots, list) and len(slots) > 0:
                slot = slots[0]
                n_mtp = slot.get("n_mtp_layers", 0)
                return {
                    "mtp_supported": n_mtp > 0,
                    "n_mtp_layers": n_mtp,
                    "message": f"MTP layers: {n_mtp}" if n_mtp > 0 else "NO MTP LAYERS DETECTED"
                }
    except Exception as e:
        return {"mtp_supported": False, "error": str(e)}
    
    return {"mtp_supported": False, "error": "Could not connect to llama-server"}

def main():
    print("=" * 70)
    print("MTP Benchmark Suite - Qwen3.5-35B-A3B")
    print("=" * 70)
    print()
    
    # Check MTP support
    print("1. Checking MTP support...")
    mtp_check = check_mtp_support()
    if not mtp_check.get("mtp_supported"):
        print(f"   ⚠️  WARNING: {mtp_check.get('message', 'MTP not detected')}")
        print("   Ensure you're using MTP-enabled GGUF from unsloth/Qwen3.5-35B-A3B-MTP-GGUF")
        print("   Restart llama-server with: --spec-type draft-mtp --spec-draft-n-max 2")
        print()
    
    # Test different draft-n-max values
    draft_n_values = [1, 2, 3]
    results = []
    
    for n_max in draft_n_values:
        print(f"\n2. Testing spec-draft-n-max={n_max}")
        print("-" * 50)
        
        # Update server config
        try:
            config_payload = {"spec_draft_n_max": n_max}
            req = urllib.request.Request(
                f"{BASE_URL}/api/engine/config",
                data=json.dumps(config_payload).encode(),
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            urllib.request.urlopen(req, timeout=30)
        except:
            pass  # Server may not support dynamic config
        
        # Run benchmarks
        for i, (name, prompt) in enumerate([
            ("Cooking (JSON)", COOKING_PROMPT),
            ("Coding (Python)", CODING_PROMPT),
            ("Long Context", LONG_CONTEXT_PROMPT[:20000]) if len(LONG_CONTEXT_PROMPT) > 20000 else ("Short", CODING_PROMPT)
        ], 1):
            print(f"   Test {i}: {name}...")
            result = make_request(prompt, max_tokens=128, spec_draft_n_max=n_max)
            results.append({
                "draft_n_max": n_max,
                "test_name": name,
                **result
            })
            
            if result["success"]:
                print(f"      ✓ Prefill: {result['prefill_tps']:.1f} tok/s")
                print(f"      ✓ Decode: {result['decode_tps']:.1f} tok/s")
                print(f"      ✓ TTFT: {result['ttft_s']:.2f}s")
                if "mtp_rate" in result:
                    print(f"      ✓ MTP accept rate: {result['mtp_rate']:.2%}")
            else:
                print(f"      ✗ Error: {result['error']}")
    
    # Summary
    print("\n" + "=" * 70)
    print("BENCHMARK SUMMARY")
    print("=" * 70)
    
    # Group by draft_n_max
    by_n = {}
    for r in results:
        n = r["draft_n_max"]
        if n not in by_n:
            by_n[n] = []
        by_n[n].append(r)
    
    print(f"\n{'draft-n-max':<15} {'Test':<20} {'Prefill':<12} {'Decode':<12} {'TTFT':<10} {'MTP Rate':<12}")
    print("-" * 70)
    
    for n in sorted(by_n.keys()):
        for r in by_n[n]:
            if r["success"]:
                mtp_rate = f"{r.get('mtp_rate', 0):.2%}" if "mtp_rate" in r else "-"
                print(f"{n:<15} {r['test_name']:<20} {r['prefill_tps']:<12.1f} {r['decode_tps']:<12.1f} {r['ttft_s']:<10.2f} {mtp_rate:<12}")
    
    # Find best decode speed
    best = max([r for r in results if r["success"]], key=lambda x: x["decode_tps"], default=None)
    if best:
        print(f"\n🏆 Best decode speed: {best['decode_tps']:.1f} tok/s with draft-n-max={best['draft_n_max']}")
    
    # Save results
    results_file = "data/mtp_benchmark_results.json"
    os.makedirs(os.path.dirname(results_file), exist_ok=True)
    with open(results_file, "w") as f:
        json.dump({
            "timestamp": time.time(),
            "mtp_supported": mtp_check.get("mtp_supported", False),
            "results": results
        }, f, indent=2)
    print(f"\nResults saved to: {results_file}")
    
    return 0

if __name__ == "__main__":
    sys.exit(main())
