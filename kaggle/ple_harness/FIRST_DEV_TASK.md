# First dev task — pick one, run it, read the failure

Companion to `UNBLOCK_CHECKLIST.md` (steps (a)–(f) there produce the
environment this file assumes: VT-x on, WSL2, Docker Desktop with the WSL2
backend, `uv` + Harbor 0.20.0 in `~/ple`, [`HF_TOKEN`](UNBLOCK_CHECKLIST.md#e-hugging-face-account--gated-dataset-terms-user-only),
and a real Vertex model proxy). All CLI details below were read from the
vendored bench repo (`eval/run.py` argparse, `eval/README.md`,
`eval/dev_set.yaml`, `docs/artifacts.md`), not assumed — where a command
differs from older notes, this file wins.

Entry under test: our `titan-ple` (`google-cloud/gemini-3.8-flash`),
copied to `~/titan-ple` inside WSL (its own committed git repo on the Linux
filesystem — never `/mnt/c`). Run everything from the ple clone root
`~/ple`.

## 1. Pick ONE task: `wind-diaphragm-shear`

The dev set is the 29 tasks in `eval/dev_set.yaml` (each: `grading` ∈
`checks | rubric | checks-judge`, a 360 min limit, and deliverable paths).
For the *first* real run, choose by grading type, not by engineering appeal:

| Criterion | `wind-diaphragm-shear` (recommended first) |
|---|---|
| Grading | `checks` — programmatic grader only. **No LLM judge call**, so no `JUDGE_*` setup is needed for this task (judge is only consulted for `rubric`/`checks-judge` tasks). |
| Deliverable | One file: a `submission.zip` under the task's `/filesystem/…/output/` path (`final_message: false`). Easy to inspect by hand after the run. |
| World/MCP images | Avoids the 12 `rubric` "world" tasks (email/docs/spreadsheet/CAD over MCP), whose Docker images are ~17 GB, pre-built before the run, and which our v1 harness cannot drive yet (no MCP tools wired — it logs `mcp_not_wired`). |
| Harness fit | A calculation task: filesystem inputs → compute → zip. Exercises `bash`/`run_python`/`write_file` + verify-retry, i.e. exactly what v1 implements. |

Good *second* tasks, same shape (`checks`, single zip): `roof-deck-design`,
`seismic-diaphragm-shear`. Deliberately **defer**: the IFC-geometry tasks
(`data-center-site-model`, `data-hall-mep-routing*` — still `checks`, but
hard CAD/IFC construction) until the pipeline is proven, and every
`rubric`/`checks-judge` task until (i) MCP wiring exists and (ii) a judge is
configured (`JUDGE_BASE_URL`+`JUDGE_API_KEY`, else `MODEL_PROXY_*` is used
as judge — see `eval/README.md` "Before you run").

Task definitions themselves are **not** in the git clone: on first use
`eval/run.py` downloads the pinned dataset revision
(`tasks_repo: google/physical-engineerings-last-exam` in `dev_set.yaml`)
into `~/.cache/plebench/tasks/<commit>/` — hence the gated-access +
`HF_TOKEN` prerequisite. Nothing is graded from the submission-template's
pre-generated `artifacts/`; those belong to the template harness (probe §5,
rejected) and must never be copied into our entry.

## 2. Run it (actual `eval/run.py` CLI)

Verified flags from `eval/run.py`'s `argparse` (`_main`, line ~3303):
positional `submission`, `--tasks <comma-separated ids>`, `--env-file`,
`--trials N`, `--attempts N` (default 3), `--no-export`, `--out DIR`,
`--rebuild`, `--tasks-dir DIR`, `--regrade RUN_DIR`, `--artifacts DIR`,
and `--url/--name/--model` (only together, for an already-running server).

```bash
# [same terminal: WSL bash, cd ~/ple] — local.env holds MODEL_PROXY_* + HF_TOKEN (checklist (e)/(f))
uv run python eval/run.py ~/titan-ple --env-file local.env --tasks wind-diaphragm-shear --trials 1
```

First-run notes:

- `eval/run.py` checks **Harbor 0.20.0 + `websockets`** before starting
  (`uv tool install harbor==0.20.0 --with websockets` — checklist (d)); it
  refuses to start on a mismatch rather than failing mysterious mid-task.
- Expect, in order: Harbor preflight → dataset download (first time only,
  needs internet + accepted gated terms) → entry build (reuses the
  `kit check` build unless files changed; `--rebuild` forces) → trial in
  Docker → verifier container grading → export. A live progress tail is
  `tail -f runs/<run>/attempt1/harbor.log` (Harbor's printed "Mean" is the
  *raw* reward before scaling; the summary table/`results.json` score is
  normalized `reward / reward_scale`, 0–1).
- Exit codes: `0` success; `1` if any task ended unmeasured (counts 0 — the
  mean is then a lower bound) or artifacts are unusable; `130` on Ctrl-C
  (Harbor is asked to cancel and remove containers first; finished tasks
  stay in `results.json`/`export.json`).
- Budget honestly: the per-task cap is 360 min and a healthy harness
  finishes far sooner, but the *first* run also pays image pulls/builds and
  the dataset download. `--trials 1` (already above) keeps one task slot so
  CPU/memory contention cannot distort the result on a first attempt.

Debug variant (not for submittable artifacts): `uv run python -m kit up
~/titan-ple` starts the server in its container and prints a `ws://`
address; then `uv run python eval/run.py --url ws://127.0.0.1:<port> --name
titan-ple --tasks wind-diaphragm-shear` runs against it. `--url` runs
record **no harness digest** in `manifest.json`, so always produce the real
artifacts with the positional-entry form above.

## 3. Where everything lands

```
runs/titan-ple-<YYYYMMDD-HHMMSS>/          # default --out; attempt2/3 = evaluator retries
  results.json                             # overall + per-task scores, statuses, token usage
  export.json, artifacts/                  # the run's own exported copy (kept even with --no-export)
  attempt1/
    harbor.log                             # Harbor console output (live tail target)
    jobs/dev/wind-diaphragm-shear__<id>/
      result.json                          # Harbor trial record
      agent/titan-ple.txt                  # protocol transcript (session.log channel)
      agent/serve.log                      # our harness stdout JSONL (see §5)
      agent/egress.log, trajectory.json
      artifacts/                           # deliverables Harbor passed to the verifier
      deliverables/                        # deliverables copied out by the kit (used by --regrade)
      verifier/{grade.json, test-stdout.txt, grade.log | GRADER_FAILED.txt}
~/titan-ple/artifacts/                     # exported INTO the entry (subset runs update only that task)
  manifest.json                            # harness digest + per-task trees (do not edit)
  .gitattributes, .gitignore               # written by the kit
  wind-diaphragm-shear/
    final_message.md                       # harness final message (this task's grader ignores it)
    files/<container path, leading / stripped>   # e.g. files/filesystem/…/output/submission.zip
    deleted.txt (optional), trajectory.json (optional, never graded)
~/.cache/plebench/titan-ple/               # kit check/build logs: build.log serve.log egress.log relay.log check.json …
~/.cache/plebench/tasks/<commit>/          # downloaded dev-task definitions (cached; offline runs reuse newest finished download)
```

Review the export without Docker: `uv run python -m kit artifacts
~/titan-ple` (exit 0 = server would accept it, warnings allowed; 1 =
refused — e.g. no usable artifacts, an archive instead of a folder, Git LFS,
or size caps in `docs/artifacts.md`). Then commit harness **and**
`artifacts/` together (`git -C ~/titan-ple add -A`) — the manifest's harness
digest is checked against the submitted commit.

## 4. Inspecting a failure — classify before debugging

Read `results.json` (and the console summary table: score, status, runtime)
first, because the same "0" means four different things (trial-outcome table
in `eval/README.md`):

| What results say | Meaning | Next action |
|---|---|---|
| Measured, score < 1 | Harness ran and ended (`done`/timeout/error); deliverables were graded as-is. **This is a harness-quality result, not infra.** | Read `verifier/grade.json` + `test-stdout.txt` for *why points were lost*; then §5 logs for what the harness actually did. |
| Not started → retried (≤ `--attempts`) → measured or unmeasured | Harness exited before producing output (zero tokens / no tool+model activity). Usually model-proxy/endpoint trouble. | Check `agent/egress.log` + `serve.log` first `model_retry`/`task_start` lines; verify the proxy is up and `MODEL_PROXY_*` in `local.env` match `start.sh`. |
| `GRADER_FAILED.txt` / verifier timeout (`rubric`/`checks-judge` only) | Judge-side failure, harness deliverables are fine and snapshotted in `deliverables/`. | Fix judge settings, then re-grade **without** re-running the harness: `uv run python eval/run.py --regrade runs/titan-ple-<time> --env-file local.env`. (Not applicable to this `checks` task.) |
| Unmeasured, not re-run | Evaluator fault (Docker/Harbor/network), broken `task.toml`, or image build failure. | Read `harbor.log` tail + `result.json`; fix the environment, then re-run the same `--tasks` command. Do not debug harness code for this class. |

Useful manual checks on the export: unzip
`artifacts/wind-diaphragm-shear/files/…/submission.zip` and compare against
the *deliverables* copy in the trial folder; diff `final_message.md` against
the claim in the last `model_reply` (below). Files the harness created
outside the declared deliverable paths are **not** graded — a common
first-run failure is writing the zip to the wrong container path.

## 5. How our harness JSONL logs map to debugging

`titan-ple` logs structured, metadata-only JSON: `TitanHarness._log`
(`harness.py`) prints one line to stdout **and** forwards the identical line
via `session.log` — so the same records appear in **both**
`agent/serve.log` (stdout) and `agent/titan-ple.txt` (protocol transcript).
No task content/instructions are ever logged (entry README); fields are
sizes, counts, exit codes and durations. Filter in WSL, e.g.:

```bash
RUN=runs/titan-ple-<time>/attempt1/jobs/dev/wind-diaphragm-shear__<id>
grep '"event": "task_start"'   $RUN/agent/serve.log                          # model env injected? MCP present?
grep -E '"event": "(tool_error|tool_bad_args|model_retry)"' $RUN/agent/serve.log
python3 -c "import json,sys; [print(json.loads(l).get('event')) for l in open(sys.argv[1]) if l.startswith('{')]" $RUN/agent/serve.log | sort | uniq -c
```

| `event` (harness.py) | Tells you | Typical fix |
|---|---|---|
| `task_start` (`model`, `agent_timeout_sec`, `instruction_chars`, `mcp_servers`) | Session wired correctly; which model the evaluator injected; whether the task offered MCP servers. | Model `?`/missing → env/proxy problem, not task problem. `mcp_servers>0` on this task would be surprising — re-check task choice. |
| `mcp_not_wired` | v1 gap hit (task serves app tools we don't call). | Expected on world/rubric tasks; on `wind-diaphragm-shear` it should **not** appear. If it does, the task is MCP-shaped — pick another first task and schedule MCP wiring. |
| `model_reply` (`step`, `tool_calls`, `finish_reason`, `content_chars`) | Loop progress heartbeat. | A long run of replies with `tool_calls: 0` and short content = model spinning/nudging (`MAX_NUDGES`); stalls here point at the model/proxy, stalls at `tool` point at the task container. |
| `tool` (`tool=bash/run_python/read_file/write_file`, `exit_code`, `timed_out`, `secs`, `bytes`, `path`) | Every tool execution's outcome. This is the primary "what did the harness actually do" record. | Repeated `exit_code != 0` on `bash` for writing the zip → wrong path/tool usage; `timed_out: true` on `run_python` → computation too big for one call (split it); zero `write_file` events = deliverable was never produced. |
| `tool_error` / `tool_bad_args` | Protocol-level tool failures (bad JSON args, `TaskError`). | Model emitting malformed calls — prompt/tool-schema issue, visible without any grader. |
| `model_retry` (`status`, `wait_sec`) / `context_trimmed` | Transient provider errors being backed off (5→120 s), or context auto-trimming after a length overflow. | Retries exhausting then task death = proxy/rate-limit/key problem (§4 row 2). Frequent trims = watch `RESULT_CHARS`/step budget. |
| `verify_done` (`passed`, `chars`), `verify_issues` (`round`), `verify_skipped_low_time` | The verify-and-retry loop: verifier conversation re-inspected deliverables read-only. | `verify_done passed:false` followed by more `tool` events = fix rounds happened (good). `verify_issues` at the round cap then `done` = harness gave up unverified — compare its `final_message.md` claim against the zip contents. Skipped-low-time near the deadline is by design (`TITAN_WRAP_UP_SEC`). |

Cross-reference order for a graded-but-low score: (1) `verifier/grade.json`
+ `test-stdout.txt` — what the grader measured; (2) exported zip contents —
what was actually submitted; (3) `serve.log` `tool`/`verify_*` events — why
the harness produced that. If (2) is empty/missing, the bug is in the
harness loop (check `tool_error`); if (2) exists but (1) is low, the bug is
engineering content, and the offline loop (`python offline_test.py`, fake
model + local sandbox) remains the fastest place to iterate on loop changes
before paying for another Docker run.
