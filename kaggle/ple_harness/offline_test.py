"""Offline test for TitanHarness: fake model + local sandbox session.

No Docker, no network, no API keys. Proves the agent loop, the sandboxed
`run_python` tool (including hard timeout), the verify-and-retry round trip,
workdir checker discovery, and structured logging. This does NOT run a real
PLE dev task -- that needs Docker + HF access + a model proxy (see README).

Run:  python offline_test.py
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness import TitanHarness  # noqa: E402
from local_session import LocalSession  # noqa: E402
from model_client import FakeModelClient  # noqa: E402


def is_verifier(messages) -> bool:
    return bool(messages) and "independent verifier" in str(messages[0].get("content", ""))


async def scenario_happy() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        # Instruction-visible checker in the workdir (harness may run it;
        # graders/tests paths would be excluded by policy).
        (root / "check_hello.py").write_text(
            "import pathlib; p = pathlib.Path('hello.txt'); "
            "assert p.exists() and 'hello from TITAN' in p.read_text(), 'bad hello.txt'; "
            "print('checker: hello.txt OK')\n"
        )
        saw_checker_output = {}

        def handler(messages, tools, tool_choice):
            if is_verifier(messages):
                body = str(messages[-1].get("content", ""))
                saw_checker_output["yes"] = "checker: hello.txt OK" in body
                return {"content": "PASS"}
            # worker: first call -> run_python writes the deliverable; then finish
            tool_msgs = [m for m in messages if m.get("role") == "tool"]
            if not tool_msgs:
                return {"tool_calls": [{"name": "run_python", "arguments": {
                    "code": "open('hello.txt', 'w').write('hello from TITAN\\n')\nprint('wrote')",
                    "timeout_sec": 30}}]}
            return {"content": "Wrote hello.txt containing the requested greeting."}

        session = LocalSession(root)
        harness = TitanHarness(FakeModelClient(handler=handler), verify_rounds=2)
        final = await harness.solve(session)
        assert (root / "hello.txt").read_text().strip() == "hello from TITAN"
        assert final.startswith("Wrote hello.txt"), final
        assert saw_checker_output.get("yes"), "verifier did not receive checker output"
        events = [json.loads(x)["event"] for x in session.logs]
        assert "task_start" in events and "verify_done" in events, events
        print("scenario_happy: PASS (deliverable written, checker run, verifier PASS)")


async def scenario_verify_retry() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        state = {"verify_calls": 0, "worker_turns": 0}

        def handler(messages, tools, tool_choice):
            if is_verifier(messages):
                state["verify_calls"] += 1
                if state["verify_calls"] == 1:
                    return {"content": "ISSUES:\n1. out.txt must contain exactly '42', it contains the wrong value."}
                return {"content": "PASS"}
            state["worker_turns"] += 1
            last = str(messages[-1].get("content", ""))
            if "independent verifier inspected" in last:
                return {"tool_calls": [{"name": "run_python", "arguments": {
                    "code": "open('out.txt', 'w').write('42\\n')\nprint('fixed')",
                    "timeout_sec": 30}}]}
            tool_msgs = [m for m in messages if m.get("role") == "tool"]
            if not tool_msgs:
                return {"tool_calls": [{"name": "run_python", "arguments": {
                    "code": "open('out.txt', 'w').write('wrong\\n')\nprint('wrote wrong')",
                    "timeout_sec": 30}}]}
            if state["worker_turns"] <= 3:
                return {"content": "Wrote out.txt."}
            return {"content": "Wrote out.txt with the corrected value 42."}

        session = LocalSession(root)
        harness = TitanHarness(FakeModelClient(handler=handler), verify_rounds=2)
        final = await harness.solve(session)
        assert (root / "out.txt").read_text().strip() == "42", (root / "out.txt").read_text()
        assert state["verify_calls"] == 2, state
        assert "corrected" in final, final
        print("scenario_verify_retry: PASS (ISSUES fed back, worker fixed file, verifier PASS)")


async def scenario_python_timeout() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        observed = {}

        def handler(messages, tools, tool_choice):
            if is_verifier(messages):
                return {"content": "PASS"}
            tool_text = "\n".join(str(m.get("content", "")) for m in messages if m.get("role") == "tool")
            if "TIMED OUT" in tool_text or "timed out" in tool_text or "exit code 124" in tool_text:
                observed["timeout_fed_back"] = True
                return {"content": "The sleep script timed out as expected; wrote result.txt instead."}
            tool_msgs = [m for m in messages if m.get("role") == "tool"]
            if not tool_msgs:
                return {"tool_calls": [{"name": "run_python", "arguments": {
                    "code": "import time; time.sleep(60)\n",
                    "timeout_sec": 2}}]}
            return {"content": "Recovered from the timeout."}

        session = LocalSession(root)
        harness = TitanHarness(FakeModelClient(handler=handler), verify_rounds=1)
        started = time.monotonic()
        final = await harness.solve(session)
        elapsed = time.monotonic() - started
        assert elapsed < 30, f"timeout not enforced promptly ({elapsed:.1f}s)"
        assert observed.get("timeout_fed_back"), "timeout result was not fed back to the model"
        assert "timed out" in final, final
        print(f"scenario_python_timeout: PASS (60s sleep killed at 2s limit, elapsed {elapsed:.1f}s)")


async def main() -> None:
    await scenario_happy()
    await scenario_verify_retry()
    await scenario_python_timeout()
    print("ALL OFFLINE SCENARIOS PASSED")


if __name__ == "__main__":
    asyncio.run(main())
