# GPU/CPU Overlap (Phase 5)

Evidence: ggml instrumentation (CPU thread time) + PDH counter sampling during
bench (results/gpu-cpu-timeline/sampling.json; WPR unavailable, see results/wpr/).

## Timeline facts

- Server pass (55.8 ms synthetic long): CPU MMID loops on critical path = 39.9 ms
  (71.5%). Residual = 15.9 ms for GPU dense work + MTP draft + sampling + sync.
- Bench pass (28.51 ms): CPU MMID loops = 8.06 ms (28.3%). Residual = 20.4 ms.
- Counter sampling (decode window, last 35% of run): GPU util median **43%**
  (mean 42.1, max 67), system CPU median 23.8%. Post-load overall: GPU median 20.2%.
- Graph structure (source-verified): layers 0..20 experts on CPU, everything else
  Vulkan → scheduler inserts sync boundaries at every CPU↔GPU transition
  (graph split per layer group). CPU and GPU work is therefore largely SERIAL
  by construction in a token pass: GPU dense segments cannot overlap the
  preceding/following CPU expert segments of the same layer-group sequence.

## Determination

- **A. GPU waits for CPU: YES, dominant.** CPU expert loops are 71% of server pass;
  GPU util 43% median in decode window → GPU starved, waiting on CPU experts.
- **B. CPU waits for GPU: YES, secondary.** Inside the residual, CPU threads idle
  during Vulkan dense segments (bench residual 20.4 ms vs server 15.9 ms —
  bench has proportionally more GPU-bound segments at ncols=1).
- **C. Simultaneous execution: only within-segment** (8 CPU threads / GPU kernels
  internally parallel), not across the CPU/GPU boundary.
- **D. Synchronization barriers serialize independent work: YES** — the layer-group
  split pattern. This is the overlap opportunity: async submission so GPU dense
  of layer L+1 executes while CPU experts of layer L finish (requires scheduler
  changes in ggml-backend / llama-graph split logic; not a kernel tweak).

## Opportunity sizing (EST)

Residual ≈ 15.9 ms/pass (server). If half the GPU+sync time could overlap CPU
loops, pass −4–8 ms → tg +8–15% (before any kernel work). Combined with AVX-512
vecdot (Phase 1B), overlap is the second lever. Evidence grade: medium
(counter sampling + op timers; no ETW timeline due to admin requirement).
