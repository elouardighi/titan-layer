# LittleBit on this PC — local CPU setup

LittleBit normally needs NVIDIA CUDA + DeepSpeed. This box has an AMD RX 7800 XT (no CUDA) and
Windows, so upstream `main.py` cannot run. A CPU-only port is included here and **it works**:
it trains, saves a checkpoint, reloads it, and generates text.

Measured on this machine (facebook/opt-125m, wikitext2, 512-token sequences, batch 1):

| Checkpoint | Perplexity (wikitext2) | Notes |
|---|---|---|
| base `facebook/opt-125m` | **40.0** | float32, unquantized |
| LittleBit init, 0 steps | ~3700 | SVD + binarization, before training |
| LittleBit, 150 steps | **510** | ~6 min of CPU training |

So it is learning — but it is nowhere near usable at this amount of compute.

---

## What was changed

`main_cpu.py` (new) is `main.py` with DeepSpeed removed:

- no `import deepspeed`, no `deepspeed.initialize()` for the teacher
- teacher loaded on CPU in float32 instead of ZeRO-sharded bf16
- `bf16=False` (CPU bf16 matmuls are emulated and much slower)
- gradient checkpointing disabled (pure overhead on CPU)
- extra flags: `--max_steps`, `--max_samples`, `--seqlen`
- saving uses the non-DeepSpeed branch, and writes the real quantization flags into
  `littlebit_config.json` (upstream writes them from `args`; a first version of this port wrote
  them from `TrainingArguments`, which silently produced unloadable checkpoints)

`utils/kd_utils.py` (patched): the MSE loss no longer autocasts to bf16 on CPU.

`outputs/` holds the checkpoints, `data/` the tokenized dataset cache.

---

## How to run

The venv already exists (`.venv`, torch 2.15 CPU, transformers 4.51.3, datasets 3.4.1).

```bat
cd littlebit\LittleBit

REM quick run: 200 steps
run.bat facebook/opt-125m 200 1.0

REM longer run
..\.venv\Scripts\python.exe main_cpu.py ^
  --model_id facebook/opt-125m ^
  --dataset wikitext2 ^
  --max_steps 5000 ^
  --seqlen 512 ^
  --lr 2e-4 ^
  --residual True --use_itq True --eff_bit 1.0 ^
  --f_name opt125m-long
```

Evaluate a checkpoint:

```bat
..\.venv\Scripts\python.exe ppl.py --model outputs/opt125m-long --littlebit
..\.venv\Scripts\python.exe verify_local.py outputs/opt125m-long "The Roman Empire was"
```

Diagnostics used while porting:

```bat
..\.venv\Scripts\python.exe diag.py          REM teacher vs freshly-initialized student loss
..\.venv\Scripts\python.exe diag_init.py     REM per-layer reconstruction error of the init
```

---

## Why the quality is low (and what would fix it)

1. **Compute.** The paper trains 5 epochs over a c4 shard (millions of tokens, thousands of
   steps, 4 GPUs). This CPU does ~0.42 steps/s, so 20k steps is about **13 hours** and still
   only matches the paper's step count on a much smaller model.
2. **Model size.** 1 bit per weight on a 125M model is brutal. The per-layer reconstruction is
   already lossy at initialization (cosine ≈ 0.81), and error compounds across 72 layers.
3. **`residual` and `use_itq` are not optional here.** Without them, per-layer cosine drops to
   ≈0.53 and the model is effectively destroyed (ppl ≈ 3700 and barely moving).

Practical options, cheapest first:

- **Raise `--eff_bit`.** 2.0–4.0 gives a far better starting point and much better quality per
  step. It is no longer sub-1-bit, but on this hardware it is the only way to get a usable model.
- **Let it run overnight.** 10–20k steps is realistic (~7–13 h). Expect a real improvement, but
  still a small, heavily quantized model.
- **Change the target.** The headline result this repo is built for is compressing 7B+ models,
  which needs a GPU with ~24–80 GB VRAM.

---

## What you still cannot do on this PC

- **No GPU acceleration.** PyTorch ROCm is Linux-only, and DeepSpeed has no AMD path. Everything
  here is CPU.
- **No GGUF output.** The checkpoint is PyTorch with custom `LittleBitLinear` layers. It loads via
  `quantization.hub.LittleBitModel.from_pretrained()` and nothing else — not llama.cpp, so it will
  not drop into the TITAN/Vulkan stack.
- **`eff_bit 0.1` will not produce anything usable** at this model size and step budget.
