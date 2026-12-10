"""
TITAN LAYER - curl-based resumable downloader.

Python's urllib stalls on this repository's CDN, and curl's `-C -` resume also
stalls, but curl with an explicit byte range sustains the full available
bandwidth.  Each worker fetches 64 MB ranged chunks into a temporary file,
appends them to the .part file, verifies the LFS SHA-256 at the end and keeps
going until every file is complete.

Usage: python tools/dl_curl.py --dest models/lemonslice --jobs 6
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request

REPO = "anthonymikinka/Qwen35-35B-Layers-Split"
BASE = f"https://huggingface.co/{REPO}/resolve/main/"
API = f"https://huggingface.co/api/models/{REPO}/tree/main?recursive=true&expand=true"
CHUNK = 64 << 20

_print = threading.Lock()
_done = 0
_total = 1


def log(msg: str) -> None:
    with _print:
        print(msg, flush=True)


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def curl_range(name: str, start: int, end: int, out: str) -> bool:
    if os.path.exists(out):
        os.remove(out)
    cmd = ["curl.exe", "-sS", "-L", "--fail", "--connect-timeout", "20",
           "--speed-limit", "15000", "--speed-time", "20",
           "-r", f"{start}-{end}", "-o", out, BASE + name]
    p = subprocess.run(cmd, capture_output=True, text=True)
    want = end - start + 1
    got = os.path.getsize(out) if os.path.exists(out) else 0
    if p.returncode != 0 or got != want:
        log(f"    {name} @{start}: rc={p.returncode} got={got}/{want} "
            f"{(p.stderr or '').strip()[:110]}")
        return False
    return True


def fetch_file(item: dict, dest: str) -> dict:
    global _done
    name, size = item["path"], item["size"]
    want = (item.get("lfs") or {}).get("oid")
    out = os.path.join(dest, name)
    part = out + ".part"
    tmp = part + ".chunk"
    os.makedirs(os.path.dirname(out), exist_ok=True)

    if os.path.exists(out) and os.path.getsize(out) == size:
        if not want or sha256_file(out) == want:
            return {"file": name, "status": "cached", "bytes": size}
        os.replace(out, out + ".corrupt")

    failures = 0
    while True:
        have = os.path.getsize(part) if os.path.exists(part) else 0
        if have >= size:
            break
        end = min(have + CHUNK, size) - 1
        if curl_range(name, have, end, tmp):
            with open(tmp, "rb") as src, open(part, "ab") as dst:
                while True:
                    b = src.read(1 << 23)
                    if not b:
                        break
                    dst.write(b)
                dst.flush()
                os.fsync(dst.fileno())
            n = os.path.getsize(tmp)
            _done += n
            failures = 0
        else:
            failures += 1
            if failures > 12:
                raise RuntimeError(f"{name}: giving up after {failures} failures at {have}")
            time.sleep(min(20, 2 + failures * 2))
    if os.path.exists(tmp):
        os.remove(tmp)
    got = os.path.getsize(part)
    if got != size:
        raise RuntimeError(f"{name}: incomplete {got}/{size}")
    if want and sha256_file(part) != want:
        os.remove(part)
        raise RuntimeError(f"{name}: sha256 mismatch, deleted for retry")
    os.replace(part, out)
    return {"file": name, "status": "ok", "bytes": size}


def main() -> int:
    global _total, _done
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", required=True)
    ap.add_argument("--jobs", type=int, default=6)
    args = ap.parse_args()
    os.makedirs(args.dest, exist_ok=True)

    with urllib.request.urlopen(API, timeout=60) as r:
        items = [f for f in json.load(r) if f.get("type") == "file"]
    items.sort(key=lambda f: (0 if f["path"] == "shared.gguf" else 1, f["path"]))
    _total = sum(i["size"] for i in items)
    for it in items:
        p = os.path.join(args.dest, it["path"])
        q = p + ".part"
        if os.path.exists(p):
            _done += os.path.getsize(p)
        elif os.path.exists(q):
            _done += os.path.getsize(q)
    log(f"{len(items)} files, {_total/1e9:.2f} GB -> {args.dest} "
        f"({_done/1e9:.2f} GB present), {args.jobs} jobs")

    stop = threading.Event()

    def progress():
        last, last_t = _done, time.time()
        while not stop.wait(20):
            d = _done
            now = time.time()
            log(f"[{d/1e9:6.2f}/{_total/1e9:6.2f} GB] {(d-last)/1e6/max(now-last_t,1e-6):5.2f} MB/s")
            last, last_t = d, now

    threading.Thread(target=progress, daemon=True).start()

    errors: list[str] = []

    def work(it):
        for attempt in range(3):
            try:
                res = fetch_file(it, args.dest)
                log(f"  done {it['path']} ({res['status']})")
                return
            except Exception as e:  # noqa: BLE001
                log(f"  [retry {attempt+1}] {it['path']}: {e}")
                time.sleep(2)
        errors.append(it["path"])

    t0 = time.time()
    with cf.ThreadPoolExecutor(args.jobs) as ex:
        list(ex.map(work, items))
    stop.set()
    log(f"finished in {(time.time()-t0)/60:.1f} min")
    if errors:
        log("FAILED: " + ", ".join(errors))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
