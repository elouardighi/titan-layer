# titan-ple — SAKILABS harness for Physical-Engineering's Last Exam

A custom agent harness for the PLE competition (`physical-engineerings-last-exam`,
deadline 2027-01-05). Upstream: <https://github.com/google-research/ple> and
<https://ple-bench.com/competition/guide>. Based on the `minimal`/`plan-verify`
sample pattern; `taskbridge.py` is copied verbatim from `sample_submissions/`
(Apache-2.0, © Google) as the samples themselves instruct.

## What an entry is

A git-committed folder containing `submission.yaml`, the harness server
(`serve.py` → `taskbridge.run(harness.solve)`), and `artifacts/` produced by
running the 29-task public dev set with the declared model. There is no
Kaggle notebook/dataset submission for the harness; Kaggle is the competition
portal and final submission mechanics are announced on ple-bench.com.

The evaluator runs your `serve` command in its own container, connects over
WebSocket, sends one `task` message (instruction, workdir, limits, optional
MCP servers), and your harness acts **in the task container** via `exec` /
`read_file` / `write_file` / `http`, finishing with `done` + summary.
6 h per task, no internet in the task container, model reachable only through
the egress proxy.

## Harness v1 (this skeleton)

- `harness.py` — `TitanHarness.solve(session)`: one tool-calling loop
  (`bash`, `read_file`, `write_file`, `run_python`) with deadline-aware
  wrap-up, transient-error retries, and context trimming.
- `run_python` — sandboxed execution tool: writes the script into the task
  container and runs it under a hard `timeout Ns` kill.
- Verify-and-retry: when the worker tries to finish, a separate verifier
  conversation inspects deliverables (workdir listing, re-reads, and any
  *instruction-visible* `check_*.py`/`selfcheck` script in the workdir) and
  replies `PASS` or `ISSUES: …`. Issues are fed back for a fix round (default
  max 2). **Fair play:** paths resembling graders/tests/rubrics are excluded
  by policy and never read or executed; the harness never looks for grading
  scripts.
- `model_client.py` — model-agnostic client. The evaluator injects
  `MODEL_NAME` + `OPENAI_BASE_URL`/`MODEL_BASE_URL` + `OPENAI_API_KEY`/
  `MODEL_API_KEY` for whichever `google-cloud/<id>` model `submission.yaml`
  declares (switch models by editing `model_api` only). No key is ever stored
  in this repo. For local-only runs you may export `GOOGLE_API_KEY` /
  `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` and point `OPENAI_BASE_URL` at the
  kit's Vertex proxy — such entries are **not** submittable.
- Structured JSON logs (`session.log` + stdout): metadata only (tool, exit
  code, sizes, durations), never task content.
- `local_session.py` + `offline_test.py` — offline test double (subprocess
  sandbox with timeout) so the loop is testable with a fake model, no Docker.

### Known v1 gaps / next steps

1. **MCP app tools not wired** — 12 dev rubric tasks serve email/docs/
   spreadsheets/CAD over MCP; `kit check` will warn at the `mcp` stage.
   Add `taskbridge.MCPClient` tool definitions (see `custom-openai` sample).
2. No streaming; long silent reasoning turns rely on the client timeout.
3. Verifier is single-shot PASS/ISSUES (no per-deliverable rubric extraction).
4. No planner phase (compare `plan-verify` sample) — likely worth it.
5. `submission.yaml` defaults to `google-cloud/gemini-3.8-flash` (the
   `minimal` sample's model); leaderboard frontrunners use Gemini 4 Neon /
   Claude Opus 5.5 on native harnesses. Decide by dev-set score per model.

## Offline test (works anywhere, no keys)

```bash
python offline_test.py   # fake model + local sandbox: loop, verify-retry, timeout
```

## Real dev-set run (requires Linux/WSL2 + Docker + HF + a model proxy)

`kit` is Linux-only (imports `fcntl`) and builds Docker containers; on
Windows run everything inside WSL2 with the clone under `~` (not `/mnt/c`).

```bash
# 0. Prerequisites: Docker daemon (≥6 CPUs / 16 GB / ~10 GB+ disk),
#    uv, Harbor 0.20.0, gated HF dataset access (accept terms, HF_TOKEN),
#    and model access (below) + a judge (JUDGE_* or the same model proxy).
uv tool install harbor==0.20.0 --with websockets
export HF_TOKEN=<hf read token>

# 1. Copy THIS folder to its own git repo on the Linux filesystem, e.g.
#    cp -r ple_harness ~/my-harness && git -C ~/my-harness init

# 2. Local google-cloud model proxy (billed to YOUR GCP project):
gcloud auth application-default login
export VERTEXAI_PROJECT=<your-gcp-project> MODEL_PROXY_KEY=$(openssl rand -hex 24)
kit/model_proxy/start.sh &
export MODEL_PROXY_URL=http://localhost:4000

# 3. From the google-research/ple clone root:
uv run python -m kit check ~/my-harness          # must end "ready to submit"
uv run python eval/run.py ~/my-harness           # 29 dev tasks -> artifacts/
uv run python eval/run.py ~/my-harness --tasks wind-diaphragm-shear   # one task

# 4. Commit harness + artifacts together, push to GitHub:
git -C ~/my-harness add -A && git -C ~/my-harness commit -m "harness and dev artifacts"
```

Blockers on the current Windows host (2026-12-13 probe): no Docker, WSL2
cannot start (CPU virtualization disabled in firmware), no `HF_TOKEN`, no
GCP project/`gcloud`, no judge/model keys in the environment. Until those
exist, a real dev-task run is impossible here — the offline test above is
the maximum verifiable locally. Do not fabricate dev scores or artifacts.

## Grading recap

Each task scores 0–1: automated `checks`, an LLM rubric judge, or both
(`eval/dev_set.yaml` lists the 29 dev tasks and deliverable paths). Dev score
= grade of the committed `artifacts/`; hidden test set = 56 tasks, top
entries re-run there. Harness crashes/protocol violations score the task
(files already written still count); never log/retain task content.
