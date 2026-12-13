# Slot-Pool Design (Phase 3) — static hot-expert VRAM cache, no per-token uploads

## Why stock --moe-cache-mib failed (measured tg 62.2 -> 15.7)

From src/llama-moe-cache.cpp (b13016):
- build_lookup (line 1000): slot_map is a HOST weight -> scheduler starts a new
  split per MoE layer and copies via callback; the copy callback (during graph
  compute) reads selected experts, UPLOADS missing experts to the GPU cache
  synchronously, and updates the slot map. Upload stalls + extra splits
  (lookup + GPU hits + CPU misses + add per layer) explode submit/sync overhead.
- build_experts (line 1062): cached (GPU mul_mat_id with slot ids) computed first,
  then CPU mul_mat_id for misses (cpu_ids), merged by ggml_add.

## Static slot-pool variant (this design)

1. **Offline routing profile**: run representative workloads (chat, code, retrieval
   prompts) on stock build with a router-frequency patch (or reuse server logs via
   a callback) -> per-layer expert hit-frequency ranking.
2. **Static slot assignment at load**: top-K experts per CPU layer by cumulative
   frequency (target 60-75% token-weighted hit rate) are copied ONCE into a
   GPU slot bank at model load (copy_experts exists, line 1086). Slot map is a
   fixed tensor; copy callback becomes a no-op for hits (no per-token uploads).
3. **Graph**: keep stock moe-cache graph shape (lookup gets slot ids from static
   map for hits, cpu_ids mask for misses; GPU mul_mat_id over slot bank; CPU
   mul_mat_id over misses incl. zero-rows for hits — mul_mat_id already skips
   experts with zero routed rows, so CPU work scales with misses only).
4. **Placement**: nc25 base (peakP 11.88 GiB measured) leaves ~2.6 GiB under the
   14.5 GiB cap -> ~1,300 expert slots (avg expert 1,972,474 B) ~= 62/layer over
   21-25 CPU layers. nc21 leaves only ~0.8 GiB (~400 slots). Evaluate nc25 and
   nc29 (more headroom, more CPU layers to cover).

## Expected effect (EST from Phase 1A splits, to be measured)

Server pass today (nc21): CPU loops 39.9 ms (down 16.8 + gate/up 22.7) of 55.8 ms pass.
nc25 + static slots at ~65% hit rate:
- CPU loops: 39.9 x (25/21) x 0.35 (miss) ~= 16.6 ms
- GPU hits mul_mat_id: ~460 MB active bytes from VRAM + kernel overhead ~= 4-7 ms EST
- Extra splits/submit/lookup: +3-6 ms EST (submit_gpu measured 334 us/split avg)
- Residual (GPU dense + sync + MTP): ~16 ms
- EST pass ~= 41-46 ms -> tg ~78-88 synthetic (vs 73 stock synthetic long;
  production 62.2 -> ~72-80 EST). nc29 variant similar, tune by measurement.

## Implementation steps (patch plan, branch phase1a-perf)

1. Router frequency dump: patch llama-graph build_moe (selected_experts consumer)
   or moe-cache build_lookup to accumulate per-layer expert counts to a file
   (env LLAMA_ROUTE_OUT). Run: chat prompts x3 + retrieval + prose (existing suites).
2. Slot assignment tool (python): read frequencies + GGUF tensor map (brain.py
   offsets) -> slotmap.bin (per layer: expert_id -> slot or -1) + total bytes.
3. C++ patch in llama-moe-cache.cpp:
   - env LLAMA_MOE_CACHE_STATIC=<path>: load slotmap at cache init; preload slots
     via copy_experts at first use; copy() becomes no-op (return true) except
     initial preload flag; slot_map tensor = static mapping uploaded once.
   - Keep stock graph integration (build_lookup/build_experts unchanged shapes).
4. A/B server-mode (nc21/nc25/nc29 × slots on/off): tg, pass ms, needle 3/3,
   VRAM ≤14.5 GiB proc, perf classes (CPU loops should drop ∝ miss rate;
   watch submit_gpu growth from extra splits).
5. Gates: promote only if tg beats Q8BASE 62.2 (32K) with needle 3/3, then 102K
   CAND4-shape revalidation. Quality: exact-math path (no skipping) — outputs
   must match stock token-for-token at temp 0 (diff_outputs.py check).

## Risks

- Vulkan mul_mat_id efficiency for small per-expert batches (1-4 rows/expert):
  may be slow (gather-heavy). Measure before committing to full implementation:
  quick check via stock moe-cache with tiny static set? Stock dynamic path still
  uploads per token — not representative. Prototype step 3 behind env flag first.
- Split explosion submit cost: measured submit_gpu 334 us/split avg includes
  large pp graphs; decode splits are small — re-measure in A/B.
- Slot bank fragmentation across gate/up/down tensors (3 tensors per expert):
  allocate per-projection banks (gate bank, up bank, down bank) as stock does
  (get_experts per tensor).
