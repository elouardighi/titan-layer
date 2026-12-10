"""Wait for the download to finish, then validate and repack the model."""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LM = os.path.join(ROOT, "models", "lemonslice")


def done() -> bool:
    parts = [f for f in os.listdir(LM) if f.endswith((".part", ".chunk"))]
    gguf = [f for f in os.listdir(LM) if f.endswith(".gguf")]
    return not parts and len(gguf) >= 41


t0 = time.time()
while not done():
    if time.time() - t0 > 3600:
        print("timeout waiting for download")
        sys.exit(1)
    time.sleep(15)
    if int(time.time() - t0) % 60 < 15:
        gb = sum(os.path.getsize(os.path.join(LM, f)) for f in os.listdir(LM)) / 1e9
        print(f"waiting… {gb:.2f} GB", flush=True)

print("download complete, validating")
r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "verify_model.py")])
if r.returncode != 0:
    print("validation failed")
    sys.exit(2)

print("repacking")
r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "repack_model.py")])
print("repack exit", r.returncode)
sys.exit(r.returncode)
