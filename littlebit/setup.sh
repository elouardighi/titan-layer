#!/usr/bin/env bash
# LittleBit environment setup for a rented Linux + NVIDIA CUDA box.
# Tested assumptions: Ubuntu 22.04/24.04, CUDA 12.4 driver, conda available.
set -euo pipefail

REPO_URL="https://github.com/SamsungLabs/LittleBit.git"
WORKDIR="${WORKDIR:-$HOME/work}"
ENV_NAME="${ENV_NAME:-littlebit}"

echo "==> Checking GPU"
if ! command -v nvidia-smi >/dev/null 2>&1; then
  echo "ERROR: nvidia-smi not found. This must run on an NVIDIA CUDA machine." >&2
  exit 1
fi
nvidia-smi --query-gpu=name,memory.total --format=csv

echo "==> Checking conda"
if ! command -v conda >/dev/null 2>&1; then
  echo "ERROR: conda not found. Install Miniconda first:" >&2
  echo "  curl -fsSL https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh -o /tmp/miniconda.sh" >&2
  echo "  bash /tmp/miniconda.sh -b -p \$HOME/miniconda3 && eval \"\$(\$HOME/miniconda3/bin/conda shell.bash hook)\"" >&2
  exit 1
fi

echo "==> Creating workdir $WORKDIR"
mkdir -p "$WORKDIR"
cd "$WORKDIR"

if [ ! -d LittleBit ]; then
  echo "==> Cloning LittleBit"
  git clone "$REPO_URL"
else
  echo "==> LittleBit already cloned, pulling"
  git -C LittleBit pull --ff-only
fi

echo "==> Creating conda env '$ENV_NAME' (python 3.12)"
if ! conda env list | awk '{print $1}' | grep -qx "$ENV_NAME"; then
  conda create -y -n "$ENV_NAME" python=3.12
fi

# shellcheck disable=SC1091
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate "$ENV_NAME"

echo "==> Installing CUDA toolkit 12.4.1"
conda install -y nvidia/label/cuda-12.4.1::cuda-toolkit -c nvidia/label/cuda-12.4.1

cd LittleBit

echo "==> Installing base requirements"
pip install -r requirements.txt

echo "==> Installing CUDA 12.4 PyTorch (must come after requirements)"
pip install torch==2.8.0+cu124 torchvision==0.23.0+cu124 torchaudio==2.8.0+cu124 \
  --index-url https://download.pytorch.org/whl/cu124

echo "==> Installing training packages"
pip install "transformers==4.51.*" deepspeed wandb

echo "==> Verifying"
python - <<'PY'
import torch, transformers, deepspeed
print("torch        ", torch.__version__)
print("cuda avail   ", torch.cuda.is_available())
print("device       ", torch.cuda.get_device_name(0) if torch.cuda.is_available() else "none")
print("transformers ", transformers.__version__)
print("deepspeed    ", deepspeed.__version__)
PY

echo
echo "Done. Next:"
echo "  conda activate $ENV_NAME && cd $WORKDIR/LittleBit"
echo "  huggingface-cli login    # needed for gated models such as Llama"
echo "  python main.py --help"
