# Phase 1A — source map: where decode time is spent in b13016 (fac2b15)

Verified by reading vendor/llama.cpp-src-b13016 (clean tree, tag b13016).

## CPU expert kernels (the bottleneck tier)

- Expert tensor types in this UD-Q4_K_M file (verified via GGUF type ids +
  file-offset spans; full map in expert-types.txt):
  - blk0-7: gate/up = IQ4_XS (136 B/blk, 557,056 B/expert), down = Q5_K (176 B/blk, 720,896 B/expert)
  - blk8-31: gate/up = Q4_K (144 B/blk, 589,824 B/expert), down = Q5_K
  - blk32-39: gate/up = Q5_K, down = Q6_K; blk40: gate/up Q5_K, down Q5_K
  - CPU layers at nc21 (blk0-20) therefore run: IQ4_XS vecdot (8 layers),
    Q4_K vecdot (13 layers), Q5_K vecdot (down, 21 layers). No Q6_K on CPU path.
  - (Correction: an earlier audit draft mislabeled gate/up as Q5_K and down as Q6_K
    from byte-size inference; GGUF type ids + block sizes above are authoritative.
    Totals in bytes were unaffected.)
- `ggml/src/ggml-cpu/arch/x86/quants.c`
  - `ggml_vec_dot_q5_K_q8_K` (line 2345), `ggml_vec_dot_q6_K_q8_K` (line 2555),
    `ggml_vec_dot_q4_K_q8_K` (line 2167), `ggml_vec_dot_iq4_xs_q8_K` (line 4133):
    **all four are AVX2-only** (`#if defined __AVX2__` widest variant).
    **No AVX-512 variant exists for any CPU expert kernel.** Even with
    /arch:AVX512 the compiler picks the AVX2 implementations.
    (VNNI-guarded sections exist elsewhere in the file, e.g. lines 106/722,
    but __AVX512VNNI__ is 0 under MSVC /arch:AVX512 — see arch_probe.txt.)
  - Quantized activation is Q8_K (`block_q8_K`); both kernels unpack weight nibbles,
    rebuild 5/6-bit values via qh high bits, `_mm256_maddubs_epi16` (AVX2 VNNI-class
    u8×s8 dot on 256-bit), scale via `_mm256_madd_epi16`, FMA accumulate.
  - Opportunity: AVX-512 (512-bit) widening of both kernels; check macro availability
    (arch_probe result) before using VNNI intrinsics.

## Dispatch path (per token, CPU backend)

- `ggml/src/ggml-cpu/ggml-cpu.c`
  - `ggml_compute_forward_mul_mat` (line 1341) — single entry for MUL_MAT on CPU.
    1. Tiled path first: `ggml_compute_forward_mul_mat_tiled` (`tiled/tiled.cpp`,
       Q5_K/Q6_K cases at tiled.cpp:617,1171) — multi-row (batched) execution.
       Return early if handled. (Server batched verification likely lands here for
       experts when tiled conditions met; llama-bench tg256 (1 row) does not.)
    2. Activation quantization: src1 (F32 activations) converted to Q8_K into wdata
       (`from_float` / `quantize_row_q8_K`), thread-sliced by blocks, then barrier
       (`ggml_barrier`, line 1473).
    3. Chunked vec_dot loop (line 1536+): work split by rows/cols across threads
       with atomic `current_chunk` stealing; calls
       `ggml_compute_forward_mul_mat_one_chunk` (line 1554) → per-row `vec_dot`
       from `type_traits_cpu[type].vec_dot`.
  - `ggml_compute_forward_mul_mat_id` (line 1566+): MoE expert-id variant
    (router-selected experts; server batched decode path for experts).
- `ggml/src/ggml-cpu/ops.cpp:7369` calls `ggml_compute_forward_mul_mat` from the
  modern op dispatch (same implementation, ggml-cpu.c).
- `ggml/src/ggml-cpu/repack.cpp`: Q5_K/Q6_K repack for tiled kernels (lines 3733/3762).

## GPU path

- Vulkan backend (`ggml/src/ggml-vulkan/`): dense layers + GPU-resident experts run as
  Vulkan compute shaders; graph splits at CPU-expert layers force sync boundaries.
  llama-bench device line: RX 7800 XT, uma:0, rebar:1, fp16:1, bf16:1, int dot:1,
  warp 64, shared mem 32768 — cooperative-matrix path present in build.

## Instrumentation points (Phase 3 of spec)

1. `ggml_compute_forward_mul_mat`: time (a) tiled path, (b) activation quantize,
   (c) barrier wait, (d) vec_dot chunk loop — split by src0 type (Q5_K=gate/up,
   Q6_K=down, others=dense) and by tensor suffix `_exps` (expert vs dense),
   and by ncols (ne11: 1 = single-token vecdot; >1 = batched/spec-verify).
2. Inside loop: accumulate only (atomic-free per-thread arrays indexed by ith),
   export at process exit to file. Overhead check vs uninstrumented baseline.
3. Vulkan side: rely on ETW (Phase 2) + graph-split sync gaps inferred from
   CPU thread wait states; no Vulkan patch in Phase 1A.

## CPU feature ground truth

Raw CPUID in results/environment/cpuid_raw.txt.
Decoded (SDM assignments): leaf1 ECX=7ED8320B EDX=178BFBFF;
leaf7.0 EBX=F1BF97A9 ECX=00405FCE; leaf7.1 EAX=00000020.
AVX2/FMA/F16C YES; AVX512F/DQ/BW/VL YES; AVX512BF16 (leaf7.1 EAX5) YES;
AVX512-VNNI/VBMI per ECX bits 11/8 = set in raw ECX (005FCE byte1=0x5F);
AVX-VNNI (256-bit, leaf7.1 EAX4) = 0 (absent, as expected on Zen 4).
Compile-time availability under our build flags: see arch_probe.txt.
RESULT (arch_probe with /arch:AVX512, the ggml-cpu variant flags):
__AVX512F__/DQ/BW/VL/CD = 1; __AVX512VNNI__/VBMI/VBMI2/BF16/VPOPCNTDQ/IFMA = 0;
__AVXVNNI__ = 0; even __FMA__/__F16C__ = 0 under MSVC /arch:AVX512.
=> VNNI intrinsics are compiled OUT of our build today regardless of CPUID.
A VNNI kernel requires explicit macro enablement (+ runtime dispatch guard).
Silicon (raw ECX=00405FCE): ECX bits 8,11,14 set (VBMI/VNNI/VPOPCNTDQ assignments
per AMD PPR) — i.e. Zen 4 silicon almost certainly has what the build does not use.
Note: an earlier named-bit dump (cpuid.txt) used EBX-side VNNI/VBMI bits and
disagrees with the raw decode; raw hex + arch_probe are authoritative here.
