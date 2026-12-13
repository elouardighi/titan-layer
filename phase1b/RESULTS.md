# Phase 1B kernel verdict (2026-12-11, watchdog)

Variants tried (server-mode A/B, Q8BASE shape, synthetic prompts + needle):

| variant | tg_long | pass ms | needle | gate/up loop ms/pass | down loop ms/pass |
|---|---|---|---|---|---|
| Stock AVX2 (build-b13016) | 73.00 | 55.0 | 3/3 | 22.74 | 16.76 |
| AVX512 v1 (IQ4_XS+Q4_K 512b) | 43.34 | 92.3 | 3/3 | 62.62 | 30.97 (collateral) |
| AVX512 v2 (Q4_K 512b blend) | 71.88 | 55.5 | 2/3 (bug: nibble pairing; fixed by permutex2var) | 24.95 | 18.42 |
| AVX512 v3 maddubs-512 (fixed) | 69.74 | 57.5 | 3/3 | 25.18 | 16.14 |
| AVX512 v3 VNNI-512 dpbusd | 64.14 | 62.6 | 3/3 | 29.61 | 16.55 |
| ymm-VNNI masked EVEX (v4) | 68.77 | 58.4 | 3/3 | 25.33 | 16.68 |

Findings:
- All 512-bit and VNNI variants <= stock AVX2 on this 8700F (Zen4 double-pumped
  datapath; permute/assembly overheads; masked EVEX ops slow). AVX2 kernels are
  already well-tuned; SIMD widening is a dead end here. Do not retry without a
  fundamentally different instruction strategy.
- Correctness bug found+fixed en route: 64B widening broke Q4_K nibble pairing;
  permutex2var_epi64 deinterleave is the correct widening (unit-tested MATCH).
- MSVC gaps worked around: no _mm512_set_m128i / inserti128 / sign_epi8-512 /
  insertf32x8; ymm VNNI intrinsics emit VEX (AVX-VNNI, absent) -> masked EVEX forms used.
- Instrumentation overhead remains 0.0%; perf CSVs in phase1b/results/perf-*.csv.

Next lever (Phase 2): CPU/GPU overlap — scheduler split bubbles (residual
~16 ms/pass server). Then slot-pool feasibility (Phase 3 of roadmap).

## Phase 2 scheduler findings (sched1/sched2 runs)
- pre_syncs (allocator-reuse barriers): 0 — async submission already overlaps.
- Vulkan submit recording: 1595 ms total over run (~10.7 ms/forward on critical thread).
- Copy section: 26.5 s total, prefill-dominated. Path counts: fast-async 0 (never eligible),
  flag-input sync copies 9541, event-wait copies 11566, sync-copy fallback 5824, prefetch hits 0.
- Decode-window copy cost estimated <=2 ms/pass (small activation tensors) — not the decode lever.
- Prefill copy-syncs are the pp lever (5824 double-sync fallbacks); fix would be async-copy
  enablement in Vulkan backend cpy path — separate small project, pp-only benefit.

## Kernel verdict (all measured, server-mode batch-4, needle-gated)
Stock AVX2 remains fastest CPU expert path on this 8700F. AVX-512 widening and
VNNI (512b and masked ymm) all measured <= stock. Do not retry SIMD widening.
Next lever: slot-pool design study (llama-moe-cache.cpp) — see SLOTPOOL-DESIGN.md.

## Phase 3 slot-pool verdict (static slots, nc25, server A/B same binary)
- Control nc25 plain: tg_long 62.68, pass 64.0 ms. Static slots: tg_long 45.18, pass 88.8 ms (-28%).
- CPU loops DID drop: down 15.41->10.42 ms/pass, gate/up 23.50->16.20 ms/pass (hit-rate savings real).
- But copy section exploded 31.7s -> 187.3s, GPU splits 4658 -> 11407, submit_gpu 1419 -> 4015 ms.
  Stock moe-cache graph integration (lookup split + GPU hits + CPU misses + add per layer)
  serializes via copy-input event waits. Same fragmentation tax as dynamic moe-cache (tg 15.7),
  minus uploads. Static slot pool via stock graph: REJECTED (measured).
- A correct slot pool needs a fused hit/miss op in ONE graph dispatch (research project, multi-day).

## Overall Phase 1B/2/3 conclusion
Every custom-engine avenue measured <= stock on this machine:
SIMD widening/VNNI (4 variants), slot pool via stock graph, OS tuning.
Stock AVX2 + nc21 remains optimal. Remaining real levers:
1. Dual-channel RAM 32GB (hardware): bench CPU loops are DRAM-bound at 39-40 GB/s
   single-channel; dual-channel ~2x bandwidth + pagecache room. EST bench tg +17%, server pass -5-7ms.
2. Lighter quant (IQ3/IQ2 experts): bytes/token -40-60% -> EST production tg 85-110.
   Quality trade - owner decision + quality gate required.
3. Fused hit/miss slot-pool op (research): EST pass ~41-46ms if fragmentation solved.
4. Prefill copy-sync reduction: pp-only benefit (copy_synccopy fallback 5824 calls in test run).
Production defaults unchanged (CAND4 102K, Q8BASE 32K). All experiments isolated
in vendor/build-perf + branch phase1a-perf (local commit, not pushed).
