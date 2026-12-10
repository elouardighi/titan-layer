import json, threading, time, urllib.request

BASE = "http://127.0.0.1:1234/v1/chat/completions"
TOOLS = [{
    "type": "function",
    "function": {"name": "bash", "description": "Run a command",
                 "parameters": {"type": "object",
                                "properties": {"command": {"type": "string"}},
                                "required": ["command"]}},
}]


def run(label, prompt, n=64):
    payload = {
        "model": "qwen3.5-35b-a3b-titan",
        "stream": True,
        "stream_options": {"include_usage": True},
        "temperature": 0.2,
        "max_tokens": n,
        "messages": [{"role": "system", "content": "You are a coding agent."},
                     {"role": "user", "content": prompt}],
        "tools": TOOLS,
    }
    req = urllib.request.Request(BASE, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    finish = None
    done = False
    chunks = 0
    err = None
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                chunks += 1
                data = line[5:].strip()
                if data == "[DONE]":
                    done = True
                    break
                try:
                    obj = json.loads(data)
                except Exception:
                    continue
                for ch in obj.get("choices") or []:
                    if ch.get("finish_reason"):
                        finish = ch["finish_reason"]
    except Exception as e:  # noqa: BLE001
        err = f"{type(e).__name__}: {e}"
    print(f"{label}: chunks={chunks} finish={finish} done={done} err={err} "
          f"t={time.time()-t0:.1f}s")


if __name__ == "__main__":
    run("short", "List the files in the current directory.")
    long_prompt = ("Repository context line. " * 3000)
    run("long20k", long_prompt + "\n\nSummarize the repository context in one line.", 48)
    t = threading.Thread(target=run, args=("parallel-a", "Say A.", 32))
    t.start()
    run("parallel-b", "Say B.", 32)
    t.join()
