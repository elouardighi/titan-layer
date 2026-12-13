"""Entrypoint: serve TitanHarness over the PLE WebSocket protocol on $PORT.

The evaluator starts this command (see submission.yaml `serve:`), connects
one WebSocket per task, and taskbridge handles framing, cancellation, and
the final `done` message. The model endpoint/key are injected by the
evaluator via environment variables; nothing secret lives in this repo.
"""

import taskbridge
from harness import TitanHarness


def main() -> None:
    harness = TitanHarness()  # real model client is built lazily from env in solve()
    taskbridge.run(harness.solve)


if __name__ == "__main__":
    main()
