# Thread Analysis (Phase 4)

llama-bench TG256 (-r 5 internal reps × 2 invocations), built b13016, identical flags.

| config | pp2048 median | tg256 median | pass ms | verdict |
|---|---|---|---|---|
| A: -t 8 | 304.27 (300.70/307.84) | **35.55** (35.51/35.58) | 28.13 | baseline |
| B: -t 8 + affinity 0x5555 (verified ok=True) | 304.67 (303.51/305.84) | **35.58** (35.57/35.59) | 28.11 | neutral |
| C: -t 16 | 304.34 (303.89/304.79) | **33.04** (32.79/33.29) | 30.27 | **−7.1% tg** |

Notes:
- First B attempt invalid (psutil missing in system Python → affinity never set;
  tg 34.00/35.49 discarded). Re-run with ctypes SetProcessAffinityMask succeeded
  (mask 0x5555 = logicals 0,2,4,6,8,10,12,14, one per physical core, verified
  via GetLogicalProcessorInformationEx dump in results/environment/).
- Affinity is neutral for bench: Windows scheduler already spreads 8 threads
  acceptably for this workload; SMT pairing is not the bench bottleneck.
- 16 threads hurt decode (−7%) while prefill is unchanged (304.3 both) —
  consistent with earlier production finding (tb16 < tb8 at 102K): row-chunk
  splitting across SMT siblings adds sync + cache contention with no bandwidth gain
  (already DRAM-saturated at 8 threads, see cpu-kernel-breakdown).
- Baseline (5 invocations, -t 8): tg 35.07 median — thread-test A/B (35.55/35.58)
  sit +1.4% above it; within run-to-run/thermal variation. No scheduling win claimed.

Limitation: per-thread migration/context-switch counts need ETW (admin) — not captured;
conclusion rests on throughput + counter sampling (results/gpu-cpu-timeline/).
