"""
Measure real NVMe behaviour for this model file: sequential reads, random
tensor-sized reads at several queue depths, mmap page faults and the cost of
reading individual MoE experts.

Usage:
  python tools/nvme_bench.py --file models/titan/qwen3.5-35b-a3b-q4_k_m.gguf
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import mmap
import os
import random
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def seq_read(path: str, total: int = 512 << 20, chunk: int = 8 << 20) -> dict:
    t0 = time.time()
    n = 0
    with open(path, "rb", buffering=0) as f:
        while n < total:
            b = f.read(chunk)
            if not b:
                break
            n += len(b)
    dt = time.time() - t0
    return {"bytes": n, "seconds": round(dt, 2), "MBps": round(n / 1e6 / dt, 2)}


def random_reads(path: str, size: int, count: int, qd: int, seed: int = 3) -> dict:
    rng = random.Random(seed)
    file_size = os.path.getsize(path)
    offsets = [rng.randrange(0, max(1, file_size - size)) & ~4095 for _ in range(count)]
    lat = []

    def one(off):
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0))
        try:
            t = time.perf_counter()
            os.lseek(fd, off, os.SEEK_SET)
            left = size
            while left:
                b = os.read(fd, left)
                if not b:
                    break
                left -= len(b)
            return (time.perf_counter() - t) * 1e3
        finally:
            os.close(fd)

    t0 = time.time()
    if qd == 1:
        for off in offsets:
            lat.append(one(off))
    else:
        with cf.ThreadPoolExecutor(qd) as ex:
            for v in ex.map(one, offsets):
                lat.append(v)
    dt = time.time() - t0
    lat.sort()
    return {"read_size": size, "qd": qd, "count": count,
            "median_ms": round(statistics.median(lat), 3),
            "p95_ms": round(lat[int(len(lat) * 0.95) - 1], 3),
            "total_MBps": round(count * size / 1e6 / dt, 2),
            "random_iops": round(count / dt, 0)}


def mmap_read(path: str, total: int = 512 << 20) -> dict:
    t0 = time.time()
    n = 0
    with open(path, "rb") as f:
        mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            step = 8 << 20
            for off in range(0, min(total, len(mm)), step):
                n += len(mm[off:off + step])
        finally:
            mm.close()
    dt = time.time() - t0
    return {"bytes": n, "seconds": round(dt, 2), "MBps": round(n / 1e6 / dt, 2)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--json", default=None)
    args = ap.parse_args()
    import json
    p = args.file
    res = {"file": p, "size_bytes": os.path.getsize(p), "results": {}}
    print("sequential 512 MB read …")
    res["results"]["sequential"] = seq_read(p)
    print(" ", res["results"]["sequential"])
    print("mmap sequential 512 MB …")
    res["results"]["mmap"] = mmap_read(p)
    print(" ", res["results"]["mmap"])
    for size, count in ((64 << 10, 200), (1 << 20, 120), (4 << 20, 60)):
        for qd in (1, 8):
            print(f"random {size/1024:.0f} KB x{count} qd{qd} …")
            r = random_reads(p, size, count, qd)
            res["results"][f"random_{size}_{qd}"] = r
            print(" ", r)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1)
        print("wrote", args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
