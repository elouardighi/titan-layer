"""TITAN harness agent loop for Physical-Engineering's Last Exam (PLE).

Implements the competition serve protocol from the *agent* side: the
evaluator connects over WebSocket (handled by ``taskbridge``), sends one
``task`` message, and the harness drives the task container through
``session.exec`` / ``read_file`` / ``write_file`` until it returns a final
summary. See ``docs/protocol.md`` in google-research/ple.

Design (v1 skeleton, deliberately small):

* One tool-calling loop (bash / read_file / write_file / run_python) against a
  model-agnostic client (see ``model_client.py``).
* ``run_python`` is the sandboxed code-execution tool: the script is written
  into the task container and executed there with a hard timeout (the task
  container itself is the sandbox in evaluation; ``local_session.py`` provides
  the equivalent subprocess+timeout sandbox for offline runs).
* Verify-and-retry: when the model tries to finish, a separate verifier
  conversation re-inspects the deliverables in the workdir (file listing plus
  any *instruction-visible* checker script found there -- never graders) and
  replies PASS or a list of issues. Issues are fed back to the worker for a
  fix round, up to ``TITAN_VERIFY_ROUNDS`` rounds, time permitting.
* Structured JSON logging via ``session.log`` + stdout. Logs contain metadata
  only (tool names, exit codes, sizes, durations) -- never task content.
* Deadline-aware: wraps up with a tool-less summary call ``TITAN_WRAP_UP_SEC``
  before ``limits.agent_timeout_sec``; survives ``cancel`` via
  ``session.final_message`` maintained after every model reply.

Known v1 gaps (see README): no MCP app tools yet (tasks wanting email/docs/
spreadsheet MCP servers will warn at the kit's ``mcp`` stage), no streaming.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from datetime import datetime, timezone
from typing import Any, Sequence

import taskbridge
from model_client import ModelReply


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


MAX_STEPS = _int_env("TITAN_MAX_STEPS", 400)
VERIFY_ROUNDS = _int_env("TITAN_VERIFY_ROUNDS", 2)
WRAP_UP_SEC = _int_env("TITAN_WRAP_UP_SEC", 240)
RESULT_CHARS = _int_env("TITAN_RESULT_CHARS", 20_000)
RUN_PYTHON_DEFAULT_SEC = 120
RETRY_WAITS = (5, 15, 30, 60, 120)
MAX_NUDGES = 3
CONTEXT_FULL = re.compile(
    r"context.?(length|window)|prompt is too long|maximum prompt length"
    r"|exceed[^.]{0,40}(token|context)",
    re.I,
)
# Fair-play guard: graders/tests are never read or run by the harness, even if
# a similar path happens to sit in the workdir. Only files whose names clearly
# present themselves as a task-provided self-check are executed.
_GRADERISH = re.compile(r"(grader|grading|verifier|tests?/|eval/|_eval\b|rubric|solution_|answer)", re.I)
_CHECKERISH = re.compile(r"(self[_-]?check|check[_-].*\.py$|verify.*\.py$|selftest)", re.I)

SYSTEM_PROMPT = """You are an expert engineer completing a task in a Linux container with no internet access. \
Your tools act inside that container; bash starts in {workdir} and does not persist directory changes between calls. \
Read the task instruction and the starting files it points to before starting. Compute with code, not by hand. \
Write every deliverable exactly where and in the format the task asks, then re-open it to check it (existence, \
format, key numbers) before finishing. When done, reply without calling a tool: a short summary listing each \
deliverable path and its key results."""

VERIFIER_PROMPT = """You are an independent verifier for an engineering task in a Linux container. \
You are given the task instruction, the worker's claimed summary, the files present in the workdir, and the \
output of any task-provided self-check script. Use read-only tools (bash, read_file) to inspect the deliverables \
-- do NOT modify anything. Check: every requested deliverable exists at the exact path/format asked, files open \
and contain the claimed results, and numbers are internally consistent. \
Reply with exactly `PASS` if acceptable, otherwise `ISSUES:` followed by a numbered list of concrete fixes."""

WRAP_UP_MSG = {
    "role": "user",
    "content": "Time is almost up. Stop calling tools and reply with a concise summary of what you produced and where each file is.",
}


def _tool(name: str, description: str, required: dict[str, str], optional: dict[str, str] | None = None) -> dict:
    props = {k: {"type": v} for k, v in {**required, **(optional or {})}.items()}
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": props, "required": list(required)},
        },
    }


TOOLS: list[dict] = [
    _tool("bash", "Run a bash command in the task container (fresh subshell each call); returns exit code and combined output.",
          {"command": "string"}, {"timeout_sec": "integer"}),
    _tool("read_file", "Read a text file from the task container.", {"path": "string"}),
    _tool("write_file", "Create or overwrite a text file; parent folders are created automatically.",
          {"path": "string", "content": "string"}),
    _tool("run_python", "Write and run a Python script in the task container sandbox with a hard timeout. Prefer this for calculations: full script in `code`, it runs with cwd = workdir and its stdout/stderr is returned. timeout_sec defaults to 120.",
          {"code": "string"}, {"timeout_sec": "integer"}),
]

VERIFY_TOOLS: list[dict] = [
    _tool("bash", "Run a read-only bash command in the task container.", {"command": "string"}, {"timeout_sec": "integer"}),
    _tool("read_file", "Read a text file from the task container.", {"path": "string"}),
]


def clip(text: str, limit: int = RESULT_CHARS) -> str:
    if len(text) <= limit:
        return text
    half = limit // 2
    return f"{text[:half]}\n[... {len(text) - limit} characters cut ...]\n{text[-half:]}"


class TitanHarness:
    """Agent implementing the PLE serve-protocol interface via a Session."""

    def __init__(self, model_client=None, *, max_steps: int | None = None,
                 verify_rounds: int | None = None, wrap_up_sec: int | None = None) -> None:
        self.client = model_client  # built lazily in solve() if None
        self.max_steps = MAX_STEPS if max_steps is None else max_steps
        self.verify_rounds = VERIFY_ROUNDS if verify_rounds is None else verify_rounds
        self.wrap_up_sec = WRAP_UP_SEC if wrap_up_sec is None else wrap_up_sec
        self._run_counter = 0

    # -- logging ------------------------------------------------------------
    async def _log(self, session, event: str, **fields: Any) -> None:
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "harness": "titan-ple",
            "event": event,
            **fields,
        }
        line = json.dumps(record, default=str)
        print(line, flush=True)
        try:
            await session.log(line)
        except Exception:
            pass  # logging must never kill a task

    # -- tools --------------------------------------------------------------
    async def run_tool(self, session, call) -> str:
        """Execute one model tool call in the task container; return text."""
        name = call.name
        started = time.monotonic()
        try:
            args = json.loads(call.arguments or "{}")
            if not isinstance(args, dict):
                raise TypeError("arguments must be a JSON object")
        except (TypeError, ValueError) as exc:
            await self._log(session, "tool_bad_args", tool=name, error=str(exc)[:200])
            return f"error: tool arguments are not a JSON object ({exc}); send the call again"
        try:
            if name == "bash":
                timeout = int(args.get("timeout_sec") or 120)
                result = await session.exec(str(args["command"]), timeout_sec=timeout)
                await self._log(session, "tool", tool=name, exit_code=result.get("exit_code"),
                                timed_out=bool(result.get("timed_out")), secs=round(time.monotonic() - started, 2))
                text = (f"exit code {result.get('exit_code')}"
                        + (" (TIMED OUT)" if result.get("timed_out") else "")
                        + f"\n{result.get('output', '')}")
                return clip(text)
            if name == "run_python":
                timeout = int(args.get("timeout_sec") or RUN_PYTHON_DEFAULT_SEC)
                timeout = max(1, min(timeout, 600))
                self._run_counter += 1
                script = f".titan_run_{self._run_counter}.py"
                await session.write_file(script, str(args["code"]))
                # `timeout Ns` (coreutils, in the Linux task container) hard-kills
                # the script; the exec timeout is a slightly larger backstop.
                result = await session.exec(f"timeout {timeout}s python3 {script}", timeout_sec=timeout + 30)
                # Best-effort cleanup; failure is harmless (also excluded from listings).
                try:
                    await session.exec(f"rm -f {script}", timeout_sec=10)
                except Exception:
                    pass
                await self._log(session, "tool", tool=name, exit_code=result.get("exit_code"),
                                timed_out=bool(result.get("timed_out")), timeout_sec=timeout,
                                secs=round(time.monotonic() - started, 2))
                note = ""
                if result.get("timed_out"):
                    note = f"\n[script timed out after {timeout}s and was killed; fix or split the computation]"
                return clip(f"exit code {result.get('exit_code')}\n{result.get('output', '')}{note}")
            if name == "read_file":
                data = await session.read_file(str(args["path"]))
                await self._log(session, "tool", tool=name, bytes=len(data),
                                secs=round(time.monotonic() - started, 2))
                return clip(data.decode("utf-8", "replace"))
            if name == "write_file":
                written = await session.write_file(str(args["path"]), str(args["content"]))
                await self._log(session, "tool", tool=name, path=str(args["path"])[:200],
                                bytes=int(written) if isinstance(written, int) else None,
                                secs=round(time.monotonic() - started, 2))
                return f"wrote {written} bytes to {args['path']}"
            return f"error: there is no tool named {name}"
        except (taskbridge.TaskError, KeyError, ValueError, OSError) as exc:
            await self._log(session, "tool_error", tool=name, error=f"{type(exc).__name__}: {exc}"[:300])
            return f"error: {type(exc).__name__}: {exc}"

    # -- model call with retry ----------------------------------------------
    async def _complete(self, session, messages, tools, tool_choice="auto") -> ModelReply:
        waits = iter(RETRY_WAITS)
        while True:
            left = session.time_left() if hasattr(session, "time_left") else None
            budget = None
            if left is not None and left > self.wrap_up_sec:
                budget = left - self.wrap_up_sec
            try:
                if budget:
                    return await asyncio.wait_for(
                        self.client.complete(messages, tools, tool_choice), timeout=budget)
                return await self.client.complete(messages, tools, tool_choice)
            except asyncio.TimeoutError:
                raise  # caller treats this as wrap-up time
            except Exception as exc:  # openai.APIError and friends, duck-typed
                status = getattr(exc, "status_code", None)
                if status == 400 and CONTEXT_FULL.search(str(exc)):
                    if self._shorten(messages):
                        await self._log(session, "context_trimmed")
                        continue
                    raise
                wait = next(waits, None)
                retryable = status is None or status in (408, 409, 429) or (isinstance(status, int) and status >= 500)
                if wait is None or not retryable:
                    raise
                if left is not None and left <= self.wrap_up_sec:
                    raise
                await self._log(session, "model_retry", status=status, wait_sec=wait,
                                error=str(exc)[:200])
                await asyncio.sleep(wait)

    @staticmethod
    def _shorten(messages: list[dict]) -> bool:
        long_idx = [i for i, m in enumerate(messages)
                    if m.get("role") == "tool" and len(str(m.get("content", ""))) > 2000]
        if not long_idx:
            return False
        for i in long_idx[: max(1, len(long_idx) // 2)]:
            content = str(messages[i]["content"])
            messages[i]["content"] = content[:1000] + "\n[... cut to save context; re-run the tool if needed]"
        return True

    async def _report_usage(self, session, reply: ModelReply) -> None:
        if not reply.usage:
            return
        try:
            await session.usage(
                self.client.model_name,
                int(reply.usage.get("input_tokens", 0)),
                int(reply.usage.get("output_tokens", 0)),
                int(reply.usage.get("cache_read_tokens", 0)),
            )
        except Exception:
            pass

    # -- verification ---------------------------------------------------------
    async def _self_check_facts(self, session) -> tuple[str, str]:
        """Return (file_listing, checker_output) from inside the task container.

        Only *workdir-visible* files are considered. Paths that look like
        graders/tests are excluded by policy (fair play) and never executed.
        """
        listing = ""
        checker_out = ""
        try:
            res = await session.exec(
                "find . -maxdepth 4 -type f -not -name '.titan*' | head -200", timeout_sec=30)
            listing = clip(str(res.get("output", "")), 6000)
        except Exception as exc:
            listing = f"(listing failed: {exc})"
        candidates = []
        for line in listing.splitlines():
            path = line.strip().replace("\\", "/").lstrip("./")
            if not path or _GRADERISH.search(path):
                continue
            if _CHECKERISH.search(path.lower()) and path.endswith(".py"):
                candidates.append(path)
        for cand in candidates[:2]:
            try:
                res = await session.exec(f"python3 {cand}", timeout_sec=120)
                checker_out += f"\n--- {cand} (exit {res.get('exit_code')}) ---\n" + clip(str(res.get("output", "")), 4000)
            except Exception as exc:
                checker_out += f"\n--- {cand}: checker failed to run: {exc} ---\n"
        return listing, checker_out

    async def _verify(self, session, instruction: str, draft: str) -> str | None:
        """Return None (skipped), 'PASS', or the issues text to feed back."""
        left = session.time_left() if hasattr(session, "time_left") else None
        if left is not None and left < self.wrap_up_sec + 180:
            await self._log(session, "verify_skipped_low_time", seconds_left=round(left))
            return None
        listing, checker_out = await self._self_check_facts(session)
        messages = [
            {"role": "system", "content": VERIFIER_PROMPT},
            {"role": "user", "content": (
                f"Task instruction:\n{instruction}\n\n"
                f"Worker's claimed summary:\n{draft}\n\n"
                f"Files in workdir:\n{listing or '(none found)'}\n\n"
                f"Task-provided self-check output:{checker_out or ' (no checker script found in workdir)'}\n\n"
                "Inspect the deliverables read-only, then reply PASS or ISSUES: ...")},
        ]
        text = ""
        for _step in range(6):  # verifier gets a small read-only tool budget
            try:
                reply = await self._complete(session, messages, VERIFY_TOOLS, "auto")
            except asyncio.TimeoutError:
                return None
            await self._report_usage(session, reply)
            text = reply.content or text
            if not reply.tool_calls:
                break
            messages.append(reply.to_assistant_message())
            for call in reply.tool_calls:
                messages.append({"role": "tool", "tool_call_id": call.id,
                                 "content": await self.run_tool(session, call)})
        verdict = text.strip()
        await self._log(session, "verify_done", passed=verdict.upper().startswith("PASS"),
                        chars=len(verdict))
        if verdict.upper().startswith("PASS"):
            return "PASS"
        return verdict or "ISSUES: verifier returned no findings text (treat deliverables as unverified)."

    # -- main loop ------------------------------------------------------------
    async def solve(self, session) -> str:
        """Run one task on `session`; return the final summary string."""
        if self.client is None:
            from model_client import client_from_env

            self.client = client_from_env()
        limits = getattr(session, "limits", {}) or {}
        mcp = getattr(session, "mcp_servers", []) or []
        await self._log(
            session, "task_start",
            model=getattr(self.client, "model_name", "?"),
            workdir=str(getattr(session, "workdir", ""))[:120],
            agent_timeout_sec=limits.get("agent_timeout_sec"),
            instruction_chars=len(getattr(session, "instruction", "") or ""),
            mcp_servers=len(mcp),
        )
        if mcp:
            # v1 skeleton: MCP app tools are not wired yet (see README TODO).
            # The kit's `mcp` check stage will warn; rubric tasks that serve
            # apps over MCP need taskbridge.MCPClient in a later iteration.
            await self._log(session, "mcp_not_wired", mcp_servers=len(mcp))

        messages: list[dict] = [
            {"role": "system", "content": SYSTEM_PROMPT.format(workdir=getattr(session, "workdir", "/app"))},
            {"role": "user", "content": session.instruction},
        ]
        nudges = 0
        verify_rounds_used = 0
        steps = 0
        while steps < self.max_steps:
            steps += 1
            left = session.time_left() if hasattr(session, "time_left") else None
            wrap_up = left is not None and left < self.wrap_up_sec
            if wrap_up and messages[-1:] != [WRAP_UP_MSG]:
                messages.append(dict(WRAP_UP_MSG))
            try:
                reply = await self._complete(
                    session, messages, TOOLS, "none" if wrap_up else "auto")
            except asyncio.TimeoutError:
                if wrap_up or (session.time_left() is not None and session.time_left() < self.wrap_up_sec):
                    break
                continue
            await self._report_usage(session, reply)
            await self._log(session, "model_reply", step=steps,
                            tool_calls=len(reply.tool_calls),
                            finish_reason=reply.finish_reason,
                            content_chars=len(reply.content or ""))
            if reply.content:
                session.final_message = reply.content

            if reply.tool_calls and not wrap_up:
                nudges = 0
                messages.append(reply.to_assistant_message())
                for call in reply.tool_calls:
                    result_text = await self.run_tool(session, call)
                    messages.append({"role": "tool", "tool_call_id": call.id, "content": result_text})
                now_left = session.time_left() if hasattr(session, "time_left") else None
                if now_left is not None:
                    messages[-1]["content"] += f"\n[{int(now_left // 60)} minutes left]"
                continue

            # Model wants to finish (or wrap-up).
            draft = reply.content or getattr(session, "final_message", "") or \
                "No deliverable summary produced before the deadline."
            session.final_message = draft
            if wrap_up:
                return draft
            if not draft.strip():
                if nudges >= MAX_NUDGES:
                    return draft or "Task ended with an empty reply."
                nudges += 1
                messages.append(reply.to_assistant_message())
                messages.append({"role": "user", "content": "Continue the task, and finish with your summary."})
                continue
            nudges = 0
            if verify_rounds_used >= self.verify_rounds:
                return draft
            verdict = await self._verify(session, session.instruction, draft)
            if verdict is None or verdict == "PASS":
                return draft
            verify_rounds_used += 1
            await self._log(session, "verify_issues", round=verify_rounds_used)
            messages.append(reply.to_assistant_message())
            messages.append({"role": "user", "content": (
                "An independent verifier inspected your deliverables and found problems. "
                f"Fix them, re-check the files yourself, then finish again.\n\nVerifier findings:\n{clip(verdict, 6000)}")})
        return getattr(session, "final_message", "") or "Stopped at step limit; see task container files."
