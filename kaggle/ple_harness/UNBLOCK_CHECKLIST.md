# PLE local dev-run unblock checklist (VT-x → first `kit check`)

Status today (2026-12-13 probe, `TEMP\opencode\ple_kitprobe_report.txt`): the
`titan-ple` harness at `kaggle/ple_harness/` (`google-cloud/gemini-3.8-flash`)
passes offline tests, but **no real local run is possible on this Windows host
yet**: no Docker, WSL2 cannot start because firmware virtualization is
disabled, the `kit` is Linux-only (`fcntl.flock`), and there is no `HF_TOKEN`
or GCP/Vertex project. Deadline: **2027-01-05**.

This file is the ordered, minute-you-enable-VT-x runbook. Steps are annotated:

- **[USER-ONLY]** — only the human at the keyboard can do it (BIOS, account
  creation/acceptance, OAuth login, entering tokens). An agent must not fake
  or guess these values.
- **[same terminal]** — run in the stated shell shown at each step.

Nothing here requires editing harness code. The only files added for this
prep are this checklist, `run_kit_check.ps1`, and `FIRST_DEV_TASK.md`.

---

## (a) Enable VT-x / SVM in BIOS [USER-ONLY]

WSL2 and Docker Desktop's VM both need hardware virtualization. The
2026-12-13 probe reported firmware virtualization **disabled**; that reading
is **superseded on this host** by the 2026-12-15 checks below (CIM-verified
`True`). The user must still confirm step 3 (Task Manager) before installing
anything — if it says *Disabled*, use the BIOS table below (plus a reboot)
and only then proceed.

1. Shut down / restart the machine and enter BIOS/UEFI setup. Generic key
   varies by vendor; common ones:

   | Brand | Enter BIOS (at power-on) | Where the setting usually lives |
   |---|---|---|
   | Dell | `F2` (or `F12` boot menu → BIOS Setup) | **Security → Virtualization** → enable **Intel Virtualization Technology** / **Virtualization** |
   | HP | `Esc`, then `F10` BIOS Setup | **Advanced → System Options** → **Virtualization Technology (VTx)** = Enabled |
   | Lenovo | `F1`/`F2` (or Novo button) | **Security** (or **Config → CPU**) → **Intel Virtualization Technology** / **AMD-V** = Enabled |
   | ASUS | `Del` or `F2` | **Advanced → CPU Configuration** → **Intel Virtualization Technology** / **SVM Mode** = Enabled |
   | MSI | `Del` | **Settings → Advanced** (UEFI mode) → **SVM Mode** / **Intel VT-D** = Enabled |
   | Acer | `F2` | **Main** → **Virtualization Technology** = Enabled |
   | Gigabyte / others | `Del` | **Peripherals / M.I.T. → Advanced CPU** settings → **SVM Mode** / **Intel Virtualization Technology** = Enabled |

   Intel CPUs call it **VT-x** (often **Intel Virtualization Technology**);
   AMD CPUs call it **SVM** (Secure Virtual Machine) / AMD-V. The other
   related toggles (VT-d / IOMMU) are not required for WSL2; leave them unless
   Docker/WSL complains.
2. **Save & Exit** (usually `F10`). Let Windows boot fully.
3. **Verify in Task Manager** (the authoritative user-visible check):
   `Ctrl+Shift+Esc` → **Performance** tab → click **CPU** → bottom-right
   shows **Virtualization: Enabled**. If it still says *Disabled*, BIOS did
   not save the change (or a second profile/setting overrides it) — re-enter
   setup and confirm. Do not proceed to Docker installs until this reads
   *Enabled*.
4. Cross-check from PowerShell (same thing the helper script in
   `run_kit_check.ps1` reads):

   ```powershell
   Get-ComputerInfo -Property HyperVRequirements
   # look for:  Virtualization Enabled In Firmware: Yes
   ```

   Note (2026-12-15, **CIM-verified on this host**): `Get-CimInstance
   Win32_Processor` reports `VirtualizationFirmwareEnabled=True`,
   `SecondLevelAddressTranslationExtensions=True` (AMD Ryzen 7 8700F),
   and `systeminfo` reports "Virtualization Enabled In Firmware: Yes" —
   this supersedes the 2026-12-13 "disabled" reading, which was inferred
   from a blank `Get-ComputerInfo -Property HyperVRequirements` (still
   blank here). `run_kit_check.ps1`/`FIRST_RUN.ps1`/
   `INSTALL_DOCKER_WSL.ps1` therefore treat a blank `HyperVRequirements`
   as indeterminate and fall back to CIM. Task Manager (step 3 above)
   remains the authoritative user check: confirm it there before running
   `INSTALL_DOCKER_WSL.ps1 -Execute`.

## (b) WSL2 install / repair [USER-ONLY for reboot + distro user creation]

WSL2 is already present on this machine per the probe, but it cannot start
while virtualization is off. So this is **verify-and-repair first, install
only if missing**:

```powershell
# Windows PowerShell (not required to be admin for the checks):
wsl --status; wsl --list --verbose
```

- If a distro is listed with **VERSION 2**, skip the install below; after
  the BIOS change just retry `wsl -l -v` and start the distro once. If it
  still errors, run `wsl --update` (admin PowerShell), then
  `wsl --shutdown` and start it again.
- If no distro exists, install one. From an **Administrator** PowerShell
  (this may prompt a reboot — [USER-ONLY]):

  ```powershell
  wsl --install                      # default distro (Ubuntu), WSL2 engine
  # or, explicitly:
  wsl --list --online                # see available distros
  wsl --install -d Ubuntu-24.04      # pick a listed Ubuntu LTS name verbatim
  ```

  Distro choice: any current Ubuntu LTS is fine (upstream docs assume a
  Debian-family Linux with `bash`, `git`, `curl`, `openssl`). On first
  launch the distro asks you to create a Linux username/password
  [USER-ONLY interactive prompt].

- Confirm the engine is WSL2 and set the default:

  ```powershell
  wsl --set-default-version 2
  wsl --set-default Ubuntu           # adapt to the distro you installed
  wsl -l -v                          # VERSION must be 2, STATE Running after start
  ```

Inside the distro (`wsl -e bash` or the Windows Terminal Ubuntu profile —
**[same terminal: WSL bash]** from now on unless marked PowerShell):

```bash
uname -a && cat /etc/os-release | head -3
```

Keep everything PLE-related **inside the Linux filesystem under `~`, never
`/mnt/c`** (upstream `eval/README.md`, "Platform notes — Windows"): clones
made/copied from Windows often carry `core.symlinks=false` (which
`kit check` refuses) and CRLF line endings (`core.autocrlf=true`) that break
Linux `bash` scripts.

## (c) Docker Desktop + WSL2 backend [USER-ONLY install/reboot]

`kit check` stage 4 (`build`) shells out to a **local** Docker daemon —
`docker build` of the builder image, then your `install:` runs inside a
container (probe §1; `kit/README.md`: "a remote `DOCKER_HOST` is not
supported"). There is no Docker-free way past stage 4; this step is the
second hard prerequisite after VT-x.

1. Download and install **Docker Desktop for Windows** from Docker's site
   [USER-ONLY: installer may require admin + a Windows reboot]. Keep the
   default **Use the WSL 2 based engine** option.
2. Open Docker Desktop → **Settings**:
   - **General**: WSL 2 based engine on.
   - **Resources → WSL Integration**: enable integration for your distro
     (this is what puts the `docker` CLI + socket inside WSL, where `kit`
     runs).
   - **Resources → CPU/Memory**: give it at least **6 CPUs and 16.25 GB
     RAM** — that is upstream's minimum for the *largest dev task plus its
     serve stack* under Docker Desktop (`eval/README.md` platform notes).
     `kit check` alone needs less, but set it now so the first dev task
     (step (g)/`FIRST_DEV_TASK.md`) does not need a resize + restart. Disk:
     leave generous free space (≈10 GB+ for base images, more for the
     ~17 GB world images of rubric tasks).
3. Start Docker Desktop and wait for "engine running" (whale icon steady).
4. **Verify** — from PowerShell *and* from inside WSL (the WSL one is the
   one `kit` actually uses):

   ```powershell
   docker version            # PowerShell client+server
   docker run --rm hello-world
   ```

   ```bash
   docker --version && docker info --format '{{.ServerVersion}}'
   docker run --rm hello-world   # expect: "Hello from Docker!"
   ```

   If the WSL `docker` command is missing or cannot reach
   `/var/run/docker.sock`, the usual causes are: WSL Integration for the
   distro is off, Docker Desktop is not running, or the distro was started
   before integration was enabled → toggle it on, then from PowerShell
   `wsl --shutdown` and reopen the distro and retry.

## (d) `uv` + Python deps inside WSL

The kit runs from the `google-research/ple` clone root with `uv run …`
(upstream quickstart). Host deps from the clone's `pyproject.toml`
(probe §1): `pyyaml>=6`, `websockets>=13`, `python-dotenv>=1`,
`huggingface-hub>=1.31,<2` (eval only), Python `>=3.10`. `uv` resolves all
of these — there is no separate pip step for the host. (The *entry's* deps —
`openai==3.26.1`, `websockets==15.0.1` in our `requirements.txt` — are
installed later by `submission.yaml`'s `install:` **inside the Docker
builder**, not on the host.)

```bash
# [same terminal: WSL bash]
curl -LsSf https://astral.sh/uv/install.sh | sh
exec $SHELL                      # or open a fresh WSL terminal so PATH updates
uv --version && git --version

# Clone the bench repo and our harness INTO the Linux home dir:
git clone https://github.com/google-research/ple ~/ple
cp -r <path-to-ple_harness> ~/titan-ple     # copy from wherever it was staged; Linux fs only

# The entry must be the root of its OWN git repo with everything committed
# (kit `files` stage checks this), with LF endings on Linux:
cd ~/titan-ple
git init -q
git config core.autocrlf input
printf '* text=auto eol=lf\n' > .gitattributes
git add -A && git -c user.email=you@example.com -c user.name=you commit -qm "titan-ple harness (local dev copy)"
git status --porcelain           # expect: empty

# Smoke the host env (no Docker, no HF, no GCP needed yet):
cd ~/ple
uv run python -m kit models      # expect: the 11 google-cloud models listed
```

Harbor is **eval-only** (`kit check` never imports it — probe §2), but
installing it now avoids a second setup round before the first dev task:

```bash
uv tool install harbor==0.20.0 --with websockets
harbor --version                 # expect 0.20.0 (eval/run.py checks this)
```

## (e) Hugging Face account + gated dataset terms [USER-ONLY]

Needed **only at eval time** (`eval/run.py` downloads dev tasks from the
gated dataset `google/physical-engineerings-last-exam` — `tasks_repo` in
`eval/dev_set.yaml`). `kit validate` and `kit check` do **not** need it
(`kit check` uses a synthetic HELLO task). Do this step any time before the
first `eval/run.py` run; it does not block the first `kit check`.

1. [USER-ONLY] Create/sign in to a Hugging Face account.
2. [USER-ONLY] Open
   <https://huggingface.co/datasets/google/physical-engineerings-last-exam>
   and **accept the dataset terms / request access** while signed in.
   Access is granted per the dataset's terms — there is nothing to install
   in the meantime. (Until granted, `eval/run.py` downloads will fail with
   a gated-repo `401`/`403`.)
3. [USER-ONLY] Create a **read** token at
   <https://huggingface.co/settings/tokens> (name it e.g. `ple-dev-local`).
   Never commit it; never paste it into the entry repo.
4. Put it in a local env file **outside** the entry (upstream recommends
   `local.env` in the ple clone root; `*.env` is gitignored there), or
   export it in the WSL shell:

   ```bash
   # ~/ple/local.env  (outside ~/titan-ple!)
   HF_TOKEN=<hf read token>
   # or: export HF_TOKEN=<hf read token>
   ```

   Alternative equivalent: `uv run hf auth login` once in `~/ple`.

## (f) Vertex AI model proxy — what it is, and can placeholders skip it?

### What it is

Our entry declares `model_api: google-cloud/gemini-3.8-flash`, so locally
the model is reached through a proxy the kit ships:
`kit/model_proxy/` in the ple clone. `start.sh` runs a **LiteLLM proxy**
(`litellm[proxy,google]==1.90.0`) with `config.yaml`, which maps each
`google-cloud/<id>` model name to a **Vertex AI** model in **your own GCP
project** (`vertex_ai/gemini-3.8-flash`, `vertex_project: os.environ/VERTEXAI_PROJECT`,
location `global`) and authenticates clients with a shared secret
(`general_settings.master_key: os.environ/MODEL_PROXY_KEY`). It listens on
`0.0.0.0:4000` by default so Docker containers can reach it via
`host.docker.internal`. All model calls are **billed to your GCP project**
— cost depends on usage; a single `kit check` probe + smoke is tiny, dev
tasks are not.

Setup (upstream quickstart; GCP project + billing + the OAuth login are
[USER-ONLY]):

```bash
# [same terminal: WSL bash] — `gcloud` must be installed first if absent
# (Google Cloud CLI for Linux; check: command -v gcloud || <install per Google docs>)
gcloud auth application-default login        # [USER-ONLY] browser OAuth
# [USER-ONLY] create/select the GCP project beforehand and enable Vertex AI API + billing on it
export VERTEXAI_PROJECT=<your-gcp-project>
export MODEL_PROXY_KEY=$(openssl rand -hex 24)
cd ~/ple && kit/model_proxy/start.sh &       # background; serves http://localhost:4000
export MODEL_PROXY_URL=http://localhost:4000
curl -s http://localhost:4000/v1/models -H "Authorization: Bearer $MODEL_PROXY_KEY" | head -c 300
```

Keep these in `~/ple/local.env` alongside `HF_TOKEN` (outside the entry):

```bash
MODEL_PROXY_URL=http://localhost:4000
MODEL_PROXY_KEY=<same key given to start.sh>
HF_TOKEN=<hf read token>
# JUDGE_* only needed later for rubric/checks-judge dev tasks (see FIRST_DEV_TASK.md)
```

### Can `kit check` be run with placeholder `MODEL_PROXY_URL`/`KEY`? — partial yes, honest failure point

Verified against the vendored kit source (`kit/check.py`), not assumed:

- **Stage 2, `model` (settings) gate** — `runtime()` (check.py:816) calls
  `model_server_problem()` (check.py:772) *before anything is built*. For a
  `google-cloud` entry it only requires:
  - `MODEL_PROXY_URL` **present, non-empty**, and syntactically valid per
    `url_problem()` (check.py:579): an `http(s)` URL with a host, valid
    port, and no user/password/query/fragment. The literal string
    `TODO_SET_ME` **fails** this ("not an http(s) URL with a host; write it
    like `http://localhost:4000`"). But `http://localhost:4000` with nothing
    listening **passes** — the gate does no network I/O ("No network yet —
    probe §1").
  - `MODEL_PROXY_KEY` **present, non-empty**, single line (no CR/LF/NUL).
    The gate never dials it, so any dummy value passes this stage.
- **Stage 5, `model` (probe) — where placeholders honestly die.** After the
  Docker `build` stage, `Checker._model()` (check.py:1576) runs
  `docker exec python3 -I -c PROBE` inside the serve container, through the
  egress proxy, with a 150 s-per-call / 330 s exec budget. With no real
  proxy listening, or a wrong key/project, this fails with e.g.
  `[FAIL] model: google-cloud/gemini-3.8-flash through the egress proxy: …
  check the key, the model name and that its host is reachable`, and
  `listen`/`smoke`/`mcp`/`artifacts` never run. `--no-smoke` does not skip
  this probe (it only skips smoke+MCP).
- **Therefore:** `MODEL_PROXY_URL=http://localhost:4000` +
  `MODEL_PROXY_KEY=<any non-empty dummy>` is a legitimate **dry-run**: it
  proves stages 1–4 (`submission.yaml`, model-settings gate, `files`,
  Docker `build`) pass — genuinely useful for debugging Docker/build/
  `install:` before creating any GCP project — but it can never finish
  `kit check` or print `ready to submit`. The real Vertex proxy above is
  required for the probe, smoke, MCP, and any `eval/run.py` dev task.
- A local-only own-model entry (`openai/<model>`, `gemini/<model>`, …) with
  your own provider key is the other documented way to run *something*
  locally, but `kit check` then never reports `ready to submit` and the
  result is not submittable — do not change `submission.yaml` for this
  without an explicit decision.

## (g) Exact command sequence, with expected outputs per stage

Run from the ple clone root in WSL (`~/ple`), entry at `~/titan-ple`
(produced by (d)). `run_kit_check.ps1` wraps steps 1–2 from Windows.

```bash
# 0. (once, if using the real proxy) start it and export the vars — see (f).
#    For a placeholders dry-run instead:
#    export MODEL_PROXY_URL=http://localhost:4000 MODEL_PROXY_KEY=dummy-dry-run-key

# 1. Stage 1 only — no Docker, no HF, no GCP:
uv run python -m kit validate ~/titan-ple
#    expect exit 0 and e.g.:
#    ok: titan-ple, google-cloud/gemini-3.8-flash (Gemini 3.8 Flash); egress <hosts>

# 2. Full check (Docker required; real proxy required to pass stage 5):
uv run python -m kit check ~/titan-ple
#    stages print in order and stop at the first FAIL:
#    [PASS] submission.yaml …            (step 1, again)
#    [PASS] model … (settings gate)      (needs non-empty + well-formed URL — see (f))
#    [PASS] files …                      (serve files exist, LF endings, no secret-looking
#                                         files, entry is its own committed git repo)
#    [PASS] build … bundle <N> MiB, built in <s> s (or "reused …"); image …
#    [PASS] model …                      (real probe through egress proxy — placeholders die here)
#    [PASS] listen …                     (WebSocket accepted on $PORT within 120 s)
#    [PASS] smoke …                      (HELLO task writes /app/hello.txt, sends done)
#    [WARN] mcp …                        (EXPECTED for us today: v1 harness has no MCP
#                                         tools wired — see ple_harness README "Known v1 gaps")
#    [WARN] artifacts 0 of 29 dev tasks usable …   (EXPECTED until dev runs are committed)
#    final line either "ready to submit (logs in ~/.cache/plebench/titan-ple)" — only when
#    model_api is google-cloud/*, smoke passed, artifacts valid AND committed — or
#    "not ready: fix the FAIL lines above" / "the stages that ran pass, but …".
#    exit codes: 0 = every stage that ran passed (even if not yet "ready"), 1 = a stage
#    failed, 130 = interrupted. Logs: ~/.cache/plebench/titan-ple/{build,serve,egress,
#    relay}.log + check.json.
#    Faster iteration (first build only): add --rebuild once; --no-smoke skips smoke+MCP
#    (then it can never print "ready to submit").

# 3. One dev task (needs Docker + Harbor + HF_TOKEN + real proxy; see FIRST_DEV_TASK.md):
uv run python eval/run.py ~/titan-ple --env-file local.env --tasks wind-diaphragm-shear
#    expect: task download to ~/.cache/plebench/tasks/<commit>/, build reused,
#    per-task score table (normalized 0..1) + mean in results.json under
#    runs/titan-ple-<time>/, and artifacts exported to ~/titan-ple/artifacts/
#    (that one task folder + manifest.json). exit 0 ok / 1 unmeasured-or-bad-artifacts / 130 Ctrl-C.

# 4. Review artifacts without Docker:
uv run python -m kit artifacts ~/titan-ple
#    expect: per-task usable/missing/empty/refused lines + warnings; exit 0 if the
#    server would accept them (warnings allowed), 1 if refused. Add --json for machine form.
#    Then: git -C ~/titan-ple add -A && git commit … and re-run step 2 to confirm
#    everything (incl. artifacts/) is committed before expecting "ready to submit".
```

If a stage fails, stop there — `kit check` already does — and read the log
named in its output (`~/.cache/plebench/titan-ple/`, or the trial folder
under `runs/<run>/attempt1/jobs/<task>__<id>/` for eval) before changing
anything. Full failure-triage for the first dev task is in
`FIRST_DEV_TASK.md`.
