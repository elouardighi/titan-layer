# Phase 1A — Deep CPU/GPU Profiling & Decode Bottleneck Investigation

Baseline: custom llama.cpp b13016 build (`vendor/build-b13016`), commit fac2b15,
source clone `vendor/llama.cpp-src-b13016` (branch `phase1a-perf` carries the
instrumentation patch only; production stock binary in `vendor/llama.cpp/b13016`
is untouched). Model: Qwen4-35B-A3B UD-Q4_K_M split GGUF.

Status: COMPLETE (2026-12-11)
- [x] Phase 0 environment → `results/environment/` (incl. raw CPUID, arch_probe)
- [x] Source map → `results/kernel-profiling/source-map.md`
      (IQ4_XS/Q4_K/Q5_K vecdot are AVX2-only; tiled needs rows>=8; experts via mul_mat_id)
- [x] Phase 1 baseline x5 → `results/baseline/` (TG256 median 35.07, pass 28.51ms)
- [x] Phase 3 instrumentation (`vendor/build-perf`, branch phase1a-perf) bench + server runs,
      overhead 0.0% → `results/kernel-profiling/`
- [x] Phase 2 WPR: unavailable (admin required) → documented + counter-sampling fallback
      → `results/wpr/wpr-failure.txt`, `results/gpu-cpu-timeline/sampling.json`
- [x] Phase 4 thread tests A/B/C → `results/thread-analysis/` (-t16 −7%, affinity neutral)
- [x] Phase 5 GPU/CPU timeline + Phase 6 memory analysis (in reports/)
- [x] Phase 7 discrepancy RESOLVED → `reports/timing-discrepancy.md`
- [x] Reports in `reports/` (executive-summary answers spec §15) + analysis.txt

Verdict: PROCEED WITH CUSTOM ZEN 4 KERNEL (AVX-512 vecdot for IQ4_XS/Q4_K gate/up
first, then Q5_K down), validated server-mode (batch-4), not llama-bench.

Rules honored: no production binary/model/placement changes; experiments isolated
in vendor/build-* dirs; stop if VRAM >14.5 GiB; all runs reproducible from scripts/.
