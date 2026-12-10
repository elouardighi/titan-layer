"""
Resumable single-file download using curl ranged chunks.
Usage: python tools/dl_url.py --url URL --out PATH [--size BYTES] [--sha256 HEX] [--jobs 2]
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import os
import subprocess
import sys
import threading
import time

CHUNK = 64 << 20
_lock = threading.Lock()
_done = 0


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def get_range(url: str, start: int, end: int, out: str) -> bool:
    if os.path.exists(out):
        os.remove(out)
    cmd = ["curl.exe", "-sS", "-L", "--fail", "--connect-timeout", "20",
           "--speed-limit", "15000", "--speed-time", "20",
           "-r", f"{start}-{end}", "-o", out, url]
    p = subprocess.run(cmd, capture_output=True, text=True)
    want = end - start + 1
    got = os.path.getsize(out) if os.path.exists(out) else 0
    if p.returncode != 0 or got != want:
        print(f"  range {start}-{end}: rc={p.returncode} got={got}/{want} {(p.stderr or '')[:100]}", flush=True)
        return False
    return True


def main() -> int:
    global _done
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", type=int, required=True)
    ap.add_argument("--sha256", default=None)
    ap.add_argument("--jobs", type=int, default=2)
    args = ap.parse_args()

    part = args.out + ".part"
    tmpdir = os.path.join(os.path.dirname(os.path.abspath(args.out)), "_chunks")
    os.makedirs(tmpdir, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)

    ranges = [(s, min(s + CHUNK, args.size) - 1) for s in range(0, args.size, CHUNK)]
    have = set()
    for i, _ in enumerate(ranges):
        dst = os.path.join(tmpdir, f"c{i:05d}.bin")
        if os.path.exists(dst) and os.path.getsize(dst) == ranges[i][1] - ranges[i][0] + 1:
            have.add(i)
    print(f"{len(ranges)} chunks, {len(have)} already present, jobs={args.jobs}", flush=True)

    stop = threading.Event()

    def progress():
        last, last_t = sum(os.path.getsize(os.path.join(tmpdir, f)) for f in os.listdir(tmpdir)), time.time()
        while not stop.wait(20):
            now = time.time()
            d = sum(os.path.getsize(os.path.join(tmpdir, f)) for f in os.listdir(tmpdir))
            print(f"[{d/1e9:6.2f}/{args.size/1e9:6.2f} GB] {(d-last)/1e6/max(now-last_t,1e-6):5.2f} MB/s", flush=True)
            last, last_t = d, now

    threading.Thread(target=progress, daemon=True).start()

    def work(i):
        s, e = ranges[i]
        dst = os.path.join(tmpdir, f"c{i:05d}.bin")
        for attempt in range(20):
            if get_range(args.url, s, e, dst):
                return i
            time.sleep(2 + attempt)
        raise RuntimeError(f"chunk {i} failed")

    todo = [i for i in range(len(ranges)) if i not in have]
    with cf.ThreadPoolExecutor(args.jobs) as ex:
        for i in ex.map(work, todo):
            pass
    stop.set()

    print("assembling", flush=True)
    with open(part, "wb") as out:
        for i in range(len(ranges)):
            with open(os.path.join(tmpdir, f"c{i:05d}.bin"), "rb") as f:
                while True:
                    b = f.read(1 << 23)
                    if not b:
                        break
                    out.write(b)
    if os.path.getsize(part) != args.size:
        print("size mismatch", os.path.getsize(part), args.size)
        return 2
    if args.sha256:
        print("verifying sha256 …", flush=True)
        got = sha256_file(part)
        if got != args.sha256:
            print("sha256 mismatch:", got)
            return 3
    os.replace(part, args.out)
    for f in os.listdir(tmpdir):
        os.remove(os.path.join(tmpdir, f))
    os.rmdir(tmpdir)
    print("done", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
