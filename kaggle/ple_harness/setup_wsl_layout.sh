#!/usr/bin/env bash
# setup_wsl_layout.sh - PLE harness layout INSIDE WSL2 (Linux filesystem).
#
# Run AFTER kaggle\ple_harness\INSTALL_DOCKER_WSL.ps1 -Execute has passed
# (VT-x confirmed in Task Manager, Docker Desktop installed, WSL
# Integration enabled for your distro) and BEFORE FIRST_RUN.ps1. Encodes
# UNBLOCK_CHECKLIST.md steps (b) inside-WSL part, (c) verify, and (d).
#
# Usage (inside WSL bash, from your Linux home - never from /mnt/c):
#   cp <where you staged ple_harness>/setup_wsl_layout.sh ~/
#   bash ~/setup_wsl_layout.sh --dry-run                  # print plan only
#   bash ~/setup_wsl_layout.sh /path/to/ple_harness       # real run
#   PLE_HARNESS_SRC=/path/to/ple_harness bash ~/setup_wsl_layout.sh
#   PLE_REPO_URL=<override> ENTRY_DIR=$HOME/titan-ple bash ~/setup_wsl_layout.sh <src>
#
# Defaults (override only if you know why): ple clone -> ~/ple,
# entry copy -> ~/titan-ple (its OWN committed git repo, LF endings).
# Everything lands under ~ on the Linux filesystem - NEVER /mnt/c
# (Windows copies carry core.symlinks=false / CRLF that `kit check`
# refuses). See UNBLOCK_CHECKLIST.md (b)/(d).
#
# URLs used here are copied from the harness docs, not invented:
#   ple clone ....... https://github.com/google-research/ple   (UNBLOCK (d))
#   uv installer .... https://astral.sh/uv/install.sh          (UNBLOCK (d))
#   Harbor .......... `uv tool install harbor==0.20.0 --with websockets`
#                     (UNBLOCK (d); eval-only, `kit check` never imports it)
# TODO-USER items (left as explicit placeholders below, by design):
#   * HARBOR_REPO_URL: no Harbor git-clone URL is recorded anywhere in the
#     harness docs, so none is invented here. If you need a Harbor source
#     clone instead of the uv-tool install, set HARBOR_REPO_URL first.
#   * PLE_HARNESS_SRC: path to your ple_harness copy (a positional arg or
#     the env var above) - only you know where you staged it.
#   * git identity TITAN_GIT_NAME / TITAN_GIT_EMAIL (defaults mirror
#     UNBLOCK (d)'s example you/you@example.com; set your real ones).
#   * HF_TOKEN / Vertex proxy values for ~/ple/local.env (UNBLOCK (e)/(f)):
#     this script only PRINTS the template; it never writes secrets.
#   * gcloud: install per Google docs if absent (no URL recorded in docs)
#     - informational check only; not needed for layout or `kit validate`.
#
# Exit: 0 = layout done (or plan printed in --dry-run); !=0 = a step
# failed with remediation on stderr. Re-running is safe: existing clone /
# git repo / installed tools are detected and skipped, never clobbered.

set -euo pipefail

DRY_RUN=0
SRC_DIR=""
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    -h|--help)
      printf '%s\n' "usage: bash setup_wsl_layout.sh [--dry-run] [path-to-ple_harness]" "  or: PLE_HARNESS_SRC=<path> bash setup_wsl_layout.sh [--dry-run]"
      exit 0 ;;
    *) SRC_DIR="$arg" ;;
  esac
done
SRC_DIR="${SRC_DIR:-${PLE_HARNESS_SRC:-}}"

PLE_DIR="${PLE_DIR:-$HOME/ple}"
ENTRY_DIR="${ENTRY_DIR:-$HOME/titan-ple}"
PLE_REPO_URL="${PLE_REPO_URL:-https://github.com/google-research/ple}"
UV_INSTALL_URL="https://astral.sh/uv/install.sh"
HARBOR_REPO_URL="${HARBOR_REPO_URL:-}"   # TODO-USER: unset in harness docs - see header
HARBOR_DIR="${HARBOR_DIR:-$HOME/harbor}"
GIT_NAME="${TITAN_GIT_NAME:-you}"
GIT_EMAIL="${TITAN_GIT_EMAIL:-you@example.com}"
HARBOR_EXPECT_VERSION="0.20.0"

run() {
  printf '+ %s\n' "$*"
  if [ "$DRY_RUN" -eq 1 ]; then return 0; fi
  "$@"
}

die() {
  printf 'FAIL: %s\n' "$*" >&2
  exit 1
}

echo "=== setup_wsl_layout.sh (dry_run=$DRY_RUN) ==="
echo "ple clone : $PLE_DIR  <- $PLE_REPO_URL"
echo "entry     : $ENTRY_DIR"
if [ -n "$SRC_DIR" ]; then echo "harness src: $SRC_DIR"; else echo "harness src: <not given - TODO-USER, entry copy will be skipped>"; fi

# --- 0. environment sanity ---------------------------------------------------
run uname -a
if [ "$DRY_RUN" -eq 0 ]; then
  case "$HOME" in
    /mnt/*) die "\$HOME is under /mnt ($HOME): keep the layout on the Linux filesystem under ~, never /mnt/c. [UNBLOCK (b)]" ;;
  esac
  case "$ENTRY_DIR" in
    /mnt/*) die "ENTRY_DIR is under /mnt ($ENTRY_DIR): destination must be on Linux fs (default ~/titan-ple). [UNBLOCK (b)]" ;;
  esac
fi
echo "expect: Linux kernel/distro; \$HOME and entry dir NOT under /mnt/*"
echo "if-fail: you are in a Windows-mounted path - cd ~ inside WSL and re-run."

# --- 1. Docker inside WSL (the daemon `kit` actually uses) -------------------
echo ""
echo "--- step 1: docker inside WSL ---"
echo "expect: docker --version + server version + 'Hello from Docker!'"
echo "if-fail: UNBLOCK (c): Docker Desktop Settings > Resources > WSL Integration ON for this distro (Apply & Restart), then from PowerShell: wsl --shutdown, reopen distro, re-run."
if [ "$DRY_RUN" -eq 1 ]; then
  printf '%s\n' "+ docker --version && docker info --format '{{.ServerVersion}}' && docker run --rm hello-world"
else
  command -v docker >/dev/null 2>&1 || die "docker CLI missing inside WSL - enable Docker Desktop WSL Integration for this distro first (UNBLOCK (c); run INSTALL_DOCKER_WSL.ps1 -Execute on Windows)."
  docker --version
  docker info --format '{{.ServerVersion}}' >/dev/null || die "docker daemon unreachable inside WSL - is Docker Desktop running with WSL Integration on? (UNBLOCK (c))"
  docker run --rm hello-world >/dev/null || die "docker run hello-world failed inside WSL (UNBLOCK (c) step-6 remediation)."
  echo "PASS: docker works inside WSL"
fi

# --- 2. uv (host deps resolved by the ple clone's pyproject; no pip step) ----
echo ""
echo "--- step 2: uv ---"
echo "expect: uv --version prints a version (then: git --version)"
echo "if-fail: re-run the installer below manually; make sure ~/.local/bin is on PATH (or source ~/.local/bin/env)."
if [ "$DRY_RUN" -eq 1 ]; then
  printf '%s\n' "+ curl -LsSf $UV_INSTALL_URL | sh   (only if uv is absent)"
  printf '%s\n' "+ export PATH=\"\$HOME/.local/bin:\$PATH\"  # and source ~/.local/bin/env if present"
  printf '%s\n' "+ uv --version && git --version"
elif command -v uv >/dev/null 2>&1; then
  echo "PASS: uv already present: $(uv --version)"
else
  printf '%s\n' "+ curl -LsSf $UV_INSTALL_URL | sh"
  curl -LsSf "$UV_INSTALL_URL" | sh
  export PATH="$HOME/.local/bin:$PATH"
  if [ -f "$HOME/.local/bin/env" ]; then . "$HOME/.local/bin/env"; fi
  command -v uv >/dev/null 2>&1 || die "uv still not on PATH after install - open a fresh WSL terminal (or: export PATH=\"\$HOME/.local/bin:\$PATH\") and re-run. [UNBLOCK (d)]"
  uv --version
fi
if [ "$DRY_RUN" -eq 0 ]; then git --version || die "git missing inside WSL - install it with your distro package manager [TODO-USER], then re-run."; fi

# --- 3. ple clone at ~/ple ----------------------------------------------------
echo ""
echo "--- step 3: ple clone -> $PLE_DIR ---"
echo "expect: $PLE_DIR/.git exists (clone is skipped if already present)"
echo "if-fail: no network / bad URL - check PLE_REPO_URL (default $PLE_REPO_URL, UNBLOCK (d)); if $PLE_DIR exists, is non-empty and is NOT a git repo, move it aside manually [TODO-USER] - this script never deletes it."
if [ -d "$PLE_DIR/.git" ]; then
  echo "PASS: already a git clone at $PLE_DIR - skipped"
elif [ -d "$PLE_DIR" ] && [ -n "$(ls -A "$PLE_DIR" 2>/dev/null)" ]; then
  if [ "$DRY_RUN" -eq 1 ]; then printf '%s\n' "+ (would stop: $PLE_DIR is non-empty and not a git repo - TODO-USER resolve manually)"
  else die "$PLE_DIR exists, is non-empty, and is not a git repo - refusing to clobber it. Move/rename it manually [TODO-USER], then re-run."; fi
else
  run git clone "$PLE_REPO_URL" "$PLE_DIR"
fi

# --- 4. Harbor (eval-only) -----------------------------------------------------
echo ""
echo "--- step 4: Harbor $HARBOR_EXPECT_VERSION (eval-only) ---"
echo "expect: harbor --version prints $HARBOR_EXPECT_VERSION (eval/run.py refuses to start on a mismatch)"
echo "if-fail: UNBLOCK (d): re-run 'uv tool install harbor==0.20.0 --with websockets'; ensure ~/.local/bin is on PATH."
# TODO-USER: Harbor source-clone URL unknown (not in harness docs). Only if
# you set HARBOR_REPO_URL yourself do we clone it; otherwise the uv-tool
# install above/below is the documented path and no URL is invented.
if [ -n "$HARBOR_REPO_URL" ]; then
  if [ -d "$HARBOR_DIR/.git" ]; then echo "PASS: Harbor clone present at $HARBOR_DIR - skipped"
  else run git clone "$HARBOR_REPO_URL" "$HARBOR_DIR"; fi
else
  echo "TODO-USER: HARBOR_REPO_URL unset (no Harbor clone URL in harness docs) - using the documented uv-tool install instead; set HARBOR_REPO_URL only if you need a source clone."
fi
if [ "$DRY_RUN" -eq 1 ]; then
  printf '%s\n' "+ uv tool install harbor==${HARBOR_EXPECT_VERSION} --with websockets"
  printf '%s\n' "+ harbor --version   # expect $HARBOR_EXPECT_VERSION"
else
  run uv tool install "harbor==$HARBOR_EXPECT_VERSION" --with websockets
  HV="$(harbor --version 2>/dev/null || true)"
  case "$HV" in
    *"$HARBOR_EXPECT_VERSION"*) echo "PASS: harbor --version -> $HV" ;;
    *) printf 'WARN: harbor --version printed %s (expected %s) - eval/run.py will refuse to start until this matches. Re-run the uv tool install above. [UNBLOCK (d)]\n' "$HV" "$HARBOR_EXPECT_VERSION" >&2 ;;
  esac
fi

# --- 5. entry copy -> ~/titan-ple as its own committed LF git repo ------------
echo ""
echo "--- step 5: entry copy -> $ENTRY_DIR (own git repo, LF) ---"
echo "expect: git -C $ENTRY_DIR status --porcelain prints nothing (clean tree, committed)"
echo "if-fail: UNBLOCK (d) + FIRST_RUN LF check: destination must be Linux fs (never /mnt/c); keep core.autocrlf=input and .gitattributes eol=lf exactly as below."
if [ -z "$SRC_DIR" ]; then
  echo "TODO-USER: no harness source path given - entry copy SKIPPED. Re-run with: bash ~/setup_wsl_layout.sh /path/to/ple_harness   (e.g. your staged copy; it is only READ as a source)."
else
  if [ "$DRY_RUN" -eq 0 ] && [ ! -d "$SRC_DIR" ]; then die "PLE_HARNESS_SRC/SRC_DIR not found: $SRC_DIR (TODO-USER: pass the path to your ple_harness copy)."; fi
  if [ -d "$ENTRY_DIR/.git" ]; then
    echo "PASS: $ENTRY_DIR is already its own git repo - copy skipped (update it manually if needed; never copied over blindly)"
  elif [ -d "$ENTRY_DIR" ] && [ -n "$(ls -A "$ENTRY_DIR" 2>/dev/null)" ]; then
    if [ "$DRY_RUN" -eq 1 ]; then printf '%s\n' "+ (would stop: $ENTRY_DIR is non-empty and not a git repo - TODO-USER resolve manually)"
    else die "$ENTRY_DIR exists, is non-empty, and is not a git repo - refusing to clobber it. Move/rename it manually [TODO-USER], then re-run."; fi
  else
    run mkdir -p "$ENTRY_DIR"
    run cp -r "$SRC_DIR/." "$ENTRY_DIR/"
    if [ "$DRY_RUN" -eq 0 ] && [ -d "$ENTRY_DIR/__pycache__" ]; then rm -rf "$ENTRY_DIR/__pycache__"; fi
    run git -C "$ENTRY_DIR" init -q
    run git -C "$ENTRY_DIR" config core.autocrlf input
    if [ "$DRY_RUN" -eq 0 ]; then printf '* text=auto eol=lf\n' > "$ENTRY_DIR/.gitattributes"; else printf '+ printf %s > %s/.gitattributes\n' "'* text=auto eol=lf'" "$ENTRY_DIR"; fi
    run git -C "$ENTRY_DIR" add -A
    if [ -z "${TITAN_GIT_NAME:-}" ] && [ -z "${TITAN_GIT_EMAIL:-}" ]; then echo "TODO-USER: committing with placeholder identity you <you@example.com> (UNBLOCK (d) example) - set TITAN_GIT_NAME/TITAN_GIT_EMAIL to yours and re-commit if you care about authorship."; fi
    if [ "$DRY_RUN" -eq 0 ]; then
      if [ -n "$(git -C "$ENTRY_DIR" status --porcelain)" ]; then
        git -C "$ENTRY_DIR" -c "user.email=$GIT_EMAIL" -c "user.name=$GIT_NAME" commit -qm "titan-ple harness (local dev copy)"
        echo "PASS: initial commit created in $ENTRY_DIR"
      else
        echo "PASS: nothing to commit in $ENTRY_DIR"
      fi
    else
      printf '+ git -C %s -c user.email=%s -c user.name=%s commit -qm "titan-ple harness (local dev copy)"   (only if tree is non-empty)\n' "$ENTRY_DIR" "$GIT_EMAIL" "$GIT_NAME"
    fi
    if [ "$DRY_RUN" -eq 0 ]; then
      ST="$(git -C "$ENTRY_DIR" status --porcelain)"
      if [ -n "$ST" ]; then printf 'FAIL: entry tree not clean after commit:\n%s\n' "$ST" >&2; exit 1; fi
      echo "PASS: $ENTRY_DIR clean (git status --porcelain empty)"
    fi
  fi
fi

# --- 6. host smoke: kit models (no Docker/HF/GCP needed) -----------------------
echo ""
echo "--- step 6: host smoke (needs the ple clone from step 3) ---"
echo "expect: the 11 google-cloud models listed"
echo "if-fail: cd $PLE_DIR and read the uv error; this proves wrong clone/path, not a Docker or credentials problem. [UNBLOCK (d)]"
if [ "$DRY_RUN" -eq 1 ]; then
  printf '+ (cd %s && uv run python -m kit models)\n' "$PLE_DIR"
elif [ -d "$PLE_DIR/.git" ]; then
  run sh -c "cd \"$PLE_DIR\" && uv run python -m kit models"
else
  echo "WARN: ple clone missing at $PLE_DIR - smoke skipped (fix step 3 first)."
fi

# --- 7. informational: portable tools + secrets template (prints only) -------
echo ""
echo "--- step 7: next credentials (USER-ONLY; printed, never written here) ---"
if command -v gcloud >/dev/null 2>&1; then echo "info: gcloud present ($(gcloud --version 2>/dev/null | head -1 || true))."
else echo "TODO-USER: gcloud absent inside WSL - install Google Cloud CLI per Google docs before UNBLOCK (f) (no URL recorded in harness docs); not needed for layout/validate."; fi
printf '%s\n' \
  "Create $PLE_DIR/local.env (OUTSIDE the entry, gitignored there) with your real values [USER-ONLY]:" \
  "  HF_TOKEN=<hf read token>                     # UNBLOCK (e): gated dataset google/physical-engineerings-last-exam, accept terms first" \
  "  MODEL_PROXY_URL=http://localhost:4000" \
  "  MODEL_PROXY_KEY=<key given to kit/model_proxy/start.sh>" \
  "  VERTEXAI_PROJECT=<your-gcp-project>          # UNBLOCK (f): project + billing + Vertex AI API, gcloud auth application-default login"
echo "expect: values stay OUTSIDE $ENTRY_DIR (never commit a token into the entry)."

echo ""
if [ "$DRY_RUN" -eq 1 ]; then
  echo "DRY-RUN OK: plan printed above; nothing was changed. Real run: bash ~/setup_wsl_layout.sh /path/to/ple_harness"
else
  echo "LAYOUT DONE. Next (Windows PowerShell): .\\FIRST_RUN.ps1 -DryRun  then  .\\FIRST_RUN.ps1"
  echo "[UNBLOCK (g); FIRST_RUN DryRun does not need HF/Vertex to report Docker PASS.]"
fi
exit 0
