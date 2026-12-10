# LittleBit — Compression Runbook

Goal: take an existing pretrained LLM and train it down to ~1.0 (or 0.1) bits per weight with
LittleBit, then evaluate the result.

This runs on a **rented Linux + NVIDIA CUDA machine**, not on the local Windows box
(AMD RX 7800 XT + no CUDA + DeepSpeed is NVIDIA-only).

---

## 1. Pick the model to compress

LittleBit only supports these families: OPT, Llama 2/3, Phi-4, Qwen2.5/QwQ/Qwen3, Gemma 2/3.

| Model | Params | Gated? | Fits on | Good for |
|---|---|---|---|---|
| `facebook/opt-125m` | 125M | no | anything | smoke test only |
| `Qwen/Qwen2.5-0.5B` | 0.5B | no | RTX 4090 24 GB | first real run |
| `Qwen/Qwen2.5-1.5B` | 1.5B | no | RTX 4090 24 GB | **recommended target** |
| `Qwen/Qwen2.5-3B` | 3B | no | A100 40/80 GB | if quality matters |
| `meta-llama/Llama-3.2-1B` | 1B | **yes** (HF token) | RTX 4090 | if you want Llama |

Default in this runbook: **Qwen2.5-1.5B**. It is ungated, Apache-2.0, and small enough that a
single 24 GB GPU finishes in a few hours.

> Your local 35B target is Qwen3.5-MoE — that family is **not** listed as supported, so don't
> expect a ready-made path for it.

---

## 2. Rent the machine

Any of these work: RunPod, Vast.ai, Lambda, Paperspace.

- **Image:** Ubuntu 22.04 + CUDA 12.4 (RunPod "PyTorch 2.x / CUDA 12.4" templates are fine)
- **GPU:** RTX 4090 24 GB for 0.5B–1.5B, or A100 80 GB if you want headroom / 3B+
- **System RAM:** **at least 32 GB, prefer 64 GB.** The teacher model is offloaded to CPU RAM
  (`configs/zero3_inference.json` → `offload_param.device = cpu`), so you need roughly
  2–3× the model size in RAM on top of everything else.
- **Disk:** 100 GB+ (model download + tokenized dataset cache)

Rough cost: 4090 ≈ $0.35–0.70/hr, A100 80 GB ≈ $1.20–2.00/hr.

Rough time for Qwen2.5-1.5B on one 4090, 5 epochs over the c4 shard: **~1 day**. For a first
run do 1–2 epochs — see step 4.

---

## 3. Set up the environment

Copy `setup.sh` to the box and run it:

```bash
chmod +x setup.sh
./setup.sh
```

It clones `SamsungLabs/LittleBit`, creates a Python 3.12 conda env, installs the CUDA 12.4
PyTorch wheels, and pins `transformers==4.51.*`.

If you use a Qwen/Llama model, log in to HF once so the tokenizer downloads:

```bash
huggingface-cli login
```

---

## 4. Smoke test (do this first — 10 minutes)

Use the tiny dataset and a tiny model to prove the pipeline works before spending money.
`wikitext2` gives ~1k training sequences, so this is a few hundred steps.

```bash
conda activate littlebit
cd LittleBit

python main.py \
  --model_id Qwen/Qwen2.5-0.5B \
  --dataset wikitext2 \
  --data_root ./data \
  --save_dir ./outputs \
  --f_name smoke-0.5B-bit10 \
  --num_train_epochs 1 \
  --per_device_train_batch_size 2 \
  --gradient_accumulation_steps 4 \
  --lr 4e-05 \
  --warmup_ratio 0.02 \
  --l2l_loss_scale 10.0 \
  --report tensorboard \
  --quant_func SmoothSign \
  --quant_mod LittleBitLinear \
  --residual True \
  --eff_bit 1.0 \
  --kv_factor 1.0 \
  --min_split_dim 8
```

Single GPU: **omit `--ds_config_path` and do not use `deepspeed ...`** — the README says to run
plain `python main.py`. (DeepSpeed is still used internally for the teacher.)

What you are looking for:
- `Applying quantization patch...` then a trainable-parameter count
- loss printing every step and going down
- `littlebit_config.json` + `model.safetensors` in `outputs/smoke-0.5B-bit10/`

If it OOMs, halve `--per_device_train_batch_size`.

---

## 5. Real run

Same command, bigger model, real dataset, fewer epochs than the paper (the paper uses 5 epochs
on 4 GPUs — on one GPU start at 1–2):

```bash
python main.py \
  --model_id Qwen/Qwen2.5-1.5B \
  --dataset c4_wiki \
  --data_root ./data \
  --save_dir ./outputs \
  --f_name qwen2.5-1.5b-littlebit-1.0bpw \
  --num_train_epochs 2 \
  --per_device_train_batch_size 2 \
  --gradient_accumulation_steps 8 \
  --lr 4e-05 \
  --warmup_ratio 0.02 \
  --l2l_loss_scale 10.0 \
  --report tensorboard \
  --quant_func SmoothSign \
  --quant_mod LittleBitLinear \
  --residual True \
  --eff_bit 1.0 \
  --kv_factor 1.0 \
  --min_split_dim 8 \
  --use_itq True
```

Notes:
- `--use_itq True` = LittleBit-2 initialization. Free quality win, no inference cost.
- First run downloads + tokenizes c4 and caches it under `./data` — that alone takes a while.
- `--eff_bit 0.1` for the headline sub-1-bit result. Expect a real quality drop, especially on
  a small model. Get 1.0 bpp working first, then try 0.1.
- Run inside `tmux`/`screen` so a dropped SSH connection doesn't kill it.

To use all GPUs on a multi-GPU box:

```bash
deepspeed --num_gpus=4 main.py ... --ds_config_path configs/zero3.json
```

---

## 6. Evaluate

```bash
python eval.py \
  --model_id ./outputs/qwen2.5-1.5b-littlebit-1.0bpw \
  --seqlen 2048 \
  --ppl_task wikitext2,c4 \
  --zeroshot_task boolq,piqa,hellaswag,winogrande,arc_easy,arc_challenge,openbookqa
```

Baseline for comparison:

```bash
python eval.py --model_id Qwen/Qwen2.5-1.5B --fp_eval True --seqlen 2048 --ppl_task wikitext2,c4
```

---

## 7. Bringing it home (the catch)

The checkpoint is **PyTorch with custom `LittleBitLinear` layers** plus a
`littlebit_config.json`. There is **no GGUF export** in the repo.

Your TITAN setup runs GGUF through llama.cpp/Vulkan, so this checkpoint **cannot be dropped
into it**. To actually load it you need the repo's code:

```python
from quantization.hub import LittleBitModel
model = LittleBitModel.from_pretrained("./qwen2.5-1.5b-littlebit-1.0bpw")
```

That means PyTorch on the host. Your 7800 XT has no CUDA path, so options are:
- run it on CPU (it dequantizes per forward pass — slow but functional for testing)
- keep it on a cloud GPU as an inference endpoint
- write a converter into GGUF / a llama.cpp kernel for the packed binary factors (real work,
  and not something the repo provides)

Decide which one you want **before** you start the run, because it determines whether the
result is usable to you at all.

---

## 8. Gotchas

- `import deepspeed` is at module top level — **NVIDIA + CUDA required, no exceptions**
- `bf16=True` is hardcoded in the training args — needs an Ampere+ card
- Training data is fixed to `c4`, `wikitext2`, `c4_wiki` — **no custom dataset flag**
- A `teacher` copy of the same model is loaded in bf16 and offloaded to CPU RAM
- `transformers` must stay pinned to `4.51.*` or Phi attention patching breaks
