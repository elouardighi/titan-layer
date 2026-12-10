"""
TITAN LAYER - resumable parallel downloader for the LemonSlice model repository.

The Hugging Face CDN stalls long-lived range responses for this repository
after roughly 100-200 MB per connection, so the downloader uses short 8 MB
ranged requests, restarts stalled sockets quickly, and falls back to the
hf-mirror endpoint if the primary host keeps failing.  Every file is verified
against the LFS SHA-256 published by the Hugging Face API.

Usage:
  python tools/download_model.py --dest "D:/models/lemonslice" [--threads 12]
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import random
import sys
import threading
import time
import urllib.request

REPO = "anthonymikinka/Qwen35-35B-Layers-Split"
REVISION = "main"
API = f"https://huggingface.co/api/models/{REPO}/tree/{REVISION}?recursive=true&expand=true"
HOSTS = [
    f"https://huggingface.co/{REPO}/resolve/{REVISION}/",
    f"https://hf-mirror.com/{REPO}/resolve/{REVISION}/",
]
CHUNK = 2 << 20
TIMEOUT = 10
STALL_LIMIT = 8.0

_lock_print = threading.Lock()
_lock_bytes = threading.Lock()
_total = 0
_done = 0


def log(msg: str) -> None:
    with _lock_print:
        print(msg, flush=True)


def listing() -> list[dict]:
    with urllib.request.urlopen(API, timeout=60) as r:
        return [f for f in json.load(r) if f.get("type") == "file"]


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def get_range(name: str, start: int, length: int) -> bytes:
    last = None
    for host in (HOSTS[0], HOSTS[1], HOSTS[0]):
        for attempt in range(2):
            req = urllib.request.Request(host + name)
            req.add_header("User-Agent", "titan-layer/1.0")
            req.add_header("Range", f"bytes={start}-{start + length - 1}")
            req.add_header("Accept-Encoding", "identity")
            try:
                with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                    buf = bytearray()
                    last_data = time.time()
                    t_start = last_data
                    while len(buf) < length:
                        now = time.time()
                        if now - last_data > STALL_LIMIT or now - t_start > 25:
                            raise TimeoutError("stalled")
                        b = r.read(min(1 << 20, length - len(buf)))
                        if not b:
                            break
                        buf.extend(b)
                        last_data = time.time()
                    if len(buf) == length:
                        return bytes(buf)
                    last = f"short {len(buf)}/{length}"
            except Exception as e:  # noqa: BLE001
                last = f"{type(e).__name__}: {e}"
            time.sleep(0.6 + random.random())
    raise RuntimeError(f"{name} @{start}+{length}: {last}")


def download_one(item: dict, dest: str, verify: bool = True) -> dict:
    global _done
    name, size = item["path"], item["size"]
    want = (item.get("lfs") or {}).get("oid")
    out = os.path.join(dest, name)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if os.path.exists(out) and os.path.getsize(out) == size:
        if not verify or not want or sha256_file(out) == want:
            return {"file": name, "status": "cached", "bytes": size}
        os.replace(out, out + ".corrupt")

    part = out + ".part"
    if os.path.exists(part) and os.path.getsize(part) > size:
        os.remove(part)
    pos = os.path.getsize(part) if os.path.exists(part) else 0
    if pos == size:  # already complete, just verify
        pass
    t0 = time.time()
    base = pos
    with open(part, "r+b" if os.path.exists(part) else "w+b") as f:
        f.seek(pos)
        while pos < size:
            n = min(CHUNK, size - pos)
            data = get_range(name, pos, n)
            f.seek(pos)
            f.write(data)
            f.flush()
            pos += n
            with _lock_bytes:
                _done += n
        os.fsync(f.fileno())

    if os.path.getsize(part) != size:
        raise RuntimeError(f"{name}: size {os.path.getsize(part)} != {size}")
    if verify and want:
        digest = sha256_file(part)
        if digest != want:
            os.replace(part, part + ".corrupt")
            raise RuntimeError(f"{name}: sha256 mismatch")
    os.replace(part, out)
    with _lock_bytes:
        _done += size - base - (pos - base)  # no-op, keeps accounting simple
    dt = time.time() - t0
    return {"file": name, "status": "downloaded", "bytes": size,
            "MBps": round((size - base) / 1e6 / max(dt, 1e-6), 2)}


def main() -> int:
    global _total, _done
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", required=True)
    ap.add_argument("--threads", type=int, default=12)
    ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--files", nargs="*", default=None)
    args = ap.parse_args()

    os.makedirs(args.dest, exist_ok=True)
    items = listing()
    if args.files:
        items = [i for i in items if i["path"] in args.files]
    _total = sum(i["size"] for i in items)
    for it in items:
        p = os.path.join(args.dest, it["path"])
        q = p + ".part"
        if os.path.exists(p):
            _done += os.path.getsize(p)
        elif os.path.exists(q):
            _done += os.path.getsize(q)
    log(f"{len(items)} files, {_total/1e9:.2f} GB -> {args.dest} ({_done/1e9:.2f} GB present)")

    stop = threading.Event()

    def progress():
        last, last_t = _done, time.time()
        while not stop.wait(20):
            with _lock_bytes:
                d = _done
            now = time.time()
            rate = (d - last) / 1e6 / max(now - last_t, 1e-6)
            last, last_t = d, now
            log(f"[{d/1e9:6.2f}/{_total/1e9:6.2f} GB] {rate:5.2f} MB/s overall")

    threading.Thread(target=progress, daemon=True).start()

    failed: list[str] = []

    def work(it):
        for attempt in range(2):
            try:
                res = download_one(it, args.dest, verify=not args.no_verify)
                log(f"  done {it['path']} ({res['status']}, {res.get('MBps', '-')} MB/s)")
                return
            except Exception as e:  # noqa: BLE001
                log(f"  [{'retry' if attempt == 0 else 'FAIL'}] {it['path']}: {e}")
                if attempt == 0:
                    p = os.path.join(args.dest, it["path"])
                    for suf in (".part.corrupt",):
                        try:
                            os.remove(p + suf)
                        except OSError:
                            pass
                    # keep .part for resume; only mismatches are deleted above
        failed.append(it["path"])

    t0 = time.time()
    with cf.ThreadPoolExecutor(args.threads) as ex:
        list(ex.map(work, items))
    stop.set()
    log(f"finished in {time.time()-t0:.0f}s")
    if failed:
        log("FAILED: " + ", ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
