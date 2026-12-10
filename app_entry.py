"""
Frozen entry point for TITAN LAYER.exe.

The executable is a launcher for the portable folder: it serves the dashboard
on 127.0.0.1:1234, opens the browser and manages the llama.cpp engine process.
Model weights and the llama.cpp binaries stay outside the executable so they
can be inspected, replaced or deleted by the user.
"""
from __future__ import annotations

import os
import sys
import threading
import time
import webbrowser


def main() -> int:
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
        parent = os.path.dirname(base)
        if not os.path.isdir(os.path.join(base, "models")) and os.path.isdir(os.path.join(parent, "models")):
            base = parent
        sys.path.insert(0, base)
        web = os.path.join(base, "web", "dist")
        if not os.path.isdir(web):
            web = os.path.join(getattr(sys, "_MEIPASS", ""), "web", "dist")
        os.environ["TITAN_WEB_DIST"] = web
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    os.environ.setdefault("TITAN_ROOT", base)
    os.chdir(base)

    import uvicorn
    from titan_layer.server import app

    host, port = "127.0.0.1", 1234
    url = f"http://{host}:{port}"

    def open_later():
        time.sleep(2.5)
        try:
            webbrowser.open(url)
        except Exception:  # noqa: BLE001
            pass

    print("=" * 60)
    print("  TITAN LAYER - local inference gateway")
    print(f"  {url}")
    print("  model:", os.path.join(base, "models", "titan"))
    print("=" * 60)
    threading.Thread(target=open_later, daemon=True).start()
    uvicorn.run(app, host=host, port=port, log_level="info")
    return 0


if __name__ == "__main__":
    sys.exit(main())
