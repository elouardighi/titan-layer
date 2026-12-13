"""A local, in-process `Session` stand-in for offline debugging and tests.

This is NOT the competition path. In evaluation, ``taskbridge.Session``
executes commands inside the isolated task container over WebSocket, and that
container is the sandbox. `LocalSession` exists so the same harness code can
be exercised on a developer machine with a fake model: it runs shell commands
with :mod:`subprocess`, enforcing a timeout, inside a scratch directory.

Never use it to read PLE graders (fair play: the harness must not inspect
grading scripts), and never point it at directories containing secrets.

Windows note: the real task container is Linux, so the harness issues POSIX
commands (``find``, ``python3``, ``rm -f``). On a Windows dev host this shim
translates exactly those three idioms; on Linux it passes commands through
unchanged. The translation lives only in this test double.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path


def _translate_for_windows(command: str, root: Path) -> str:
    if sys.platform == "win32" and command.strip().startswith("find ."):
        # `find . -maxdepth 4 -type f ... | head -200` -> a small python walk.
        # Single-line walk (multi-line -c snippets do not survive cmd.exe).
        snippet = (
            "import os; "
            "[print(os.path.join(dp, f)) for dp, dns, fns in os.walk('.') "
            "for f in sorted(fns) if not f.startswith('.titan')]"
        )
        return f'"{sys.executable}" -c "{snippet}"'
    out = command
    if sys.platform == "win32":
        out = out.replace("python3", f'"{sys.executable}"')
        if out.strip().startswith("rm -f "):
            target = out.strip().split(None, 2)[-1].strip("'\"")
            out = f'"{sys.executable}" -c "import os; os.path.exists(r\'{target}\') and os.remove(r\'{target}\')"'
    return out


class LocalSession:
    """Implements the subset of the taskbridge Session API the harness uses."""

    def __init__(
        self,
        root: str | os.PathLike[str],
        instruction: str = "Write hello.txt containing: hello from TITAN",
        workdir: str | None = None,
        agent_timeout_sec: float | None = None,
    ) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.instruction = instruction
        self.workdir = workdir or str(self.root)
        self.limits: dict = {}
        if agent_timeout_sec is not None:
            self.limits["agent_timeout_sec"] = agent_timeout_sec
        self.mcp_servers: list = []
        self.final_message = ""
        self._deadline = (time.monotonic() + agent_timeout_sec) if agent_timeout_sec else None
        self.logs: list[str] = []
        self.usages: list[dict] = []
        self.files_written: list[str] = []

    def time_left(self) -> float | None:
        if self._deadline is None:
            return None
        return max(0.0, self._deadline - time.monotonic())

    async def log(self, text: str) -> None:
        self.logs.append(text)

    async def usage(self, model, input_tokens=0, output_tokens=0, cache_read_tokens=0) -> None:
        self.usages.append(
            {"model": model, "input_tokens": input_tokens,
             "output_tokens": output_tokens, "cache_read_tokens": cache_read_tokens}
        )

    async def exec(self, command: str, timeout_sec: int = 120) -> dict:
        # Test-double handling of coreutils `timeout Ns <cmd>`: enforce N here
        # (on Linux the real binary does it inside the task container).
        import re as _re

        m = _re.match(r"timeout\s+(\d+)s\s+(.*)", command.strip(), flags=_re.S)
        if m:
            timeout_sec = int(m.group(1)) + 5
            command = m.group(2)
        cmd = _translate_for_windows(command, self.root)
        started = time.monotonic()
        # On Windows, shell=True + timeout kills the shell but not its child
        # (the child holds the stdout pipe and the wait blocks). When the
        # translated command is a single quoted-executable invocation, run it
        # shell-less so the timeout kills the real process.
        argv = None
        if sys.platform == "win32" and cmd.lstrip().startswith('"'):
            try:
                import shlex

                argv = shlex.split(cmd)
            except ValueError:
                argv = None
        try:
            proc = await asyncio.to_thread(
                subprocess.run,
                argv if argv else cmd,
                shell=argv is None,
                cwd=str(self.root),
                capture_output=True,
                text=True,
                timeout=timeout_sec,
                errors="replace",
            )
            elapsed = time.monotonic() - started
            output = (proc.stdout or "") + (proc.stderr or "")
            return {
                "exit_code": proc.returncode,
                "output": output,
                "truncated": len(output) > 100_000,
                "timed_out": False,
                "elapsed_sec": round(elapsed, 3),
            }
        except subprocess.TimeoutExpired as exc:
            out = ""
            if exc.stdout:
                out += exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else exc.stdout
            if exc.stderr:
                out += exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else exc.stderr
            return {
                "exit_code": 124,
                "output": out + f"\n[timed out after {timeout_sec}s]",
                "truncated": False,
                "timed_out": True,
                "elapsed_sec": round(time.monotonic() - started, 3),
            }

    async def read_file(self, path: str) -> bytes:
        target = Path(path)
        if not target.is_absolute():
            target = self.root / target
        data = target.read_bytes()[: 10 * 1024 * 1024]
        return data

    async def write_file(self, path: str, data, append: bool = False) -> int:
        target = Path(path)
        if not target.is_absolute():
            target = self.root / target
        target.parent.mkdir(parents=True, exist_ok=True)
        raw = data.encode("utf-8") if isinstance(data, str) else bytes(data)
        mode = "ab" if append else "wb"
        with open(target, mode) as fh:
            fh.write(raw)
        self.files_written.append(target.name)
        return len(raw)
