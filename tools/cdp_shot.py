"""Drive the dashboard in headless Chrome over CDP to capture real screenshots."""
import asyncio
import base64
import json
import os
import subprocess
import sys
import tempfile

import websockets

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9333
URL = "http://127.0.0.1:1234/"


async def main() -> int:
    profile_dir = tempfile.mkdtemp(prefix="titan-cdp-")
    proc = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                             f"--remote-debugging-port={PORT}", f"--user-data-dir={profile_dir}",
                             "--window-size=1600,1100", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        ws_url = None
        for _ in range(40):
            try:
                import urllib.request
                with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json", timeout=2) as r:
                    tabs = json.load(r)
                page = next(t for t in tabs if t["type"] == "page")
                ws_url = page["webSocketDebuggerUrl"]
                break
            except Exception:  # noqa: BLE001
                await asyncio.sleep(0.3)
        if not ws_url:
            print("no CDP endpoint")
            return 2

        async with websockets.connect(ws_url, max_size=64 << 20) as ws:
            counter = 0

            async def cmd(method, params=None):
                nonlocal counter
                counter += 1
                await ws.send(json.dumps({"id": counter, "method": method, "params": params or {}}))
                while True:
                    msg = json.loads(await ws.recv())
                    if msg.get("id") == counter:
                        return msg.get("result", {})

            await cmd("Page.enable")
            await cmd("Runtime.enable")
            await cmd("Emulation.setDeviceMetricsOverride",
                      {"width": 1600, "height": 1100, "deviceScaleFactor": 1, "mobile": False})
            await cmd("Page.navigate", {"url": URL})
            await asyncio.sleep(4)

            script = """
            (async () => {
              const ta = document.querySelector('textarea');
              if (!ta) return 'no textarea';
              const setter = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
              setter.call(ta, 'Explain in three short bullet points how TITAN BRAIN decides which tensors stay in VRAM.');
              ta.dispatchEvent(new Event('input', { bubbles: true }));
              await new Promise(r => setTimeout(r, 300));
              const btn = [...document.querySelectorAll('.composer button')].find(b => b.textContent.includes('Send'));
              if (!btn) return 'no send button';
              btn.click();
              return 'sent';
            })()
            """
            res = await cmd("Runtime.evaluate", {"expression": script, "awaitPromise": True,
                                                 "returnByValue": True})
            print("chat:", res.get("result", {}).get("value"))
            await asyncio.sleep(30)

            for name in ("chat", "brain", "models", "performance", "lab"):
                if name != "chat":
                    await cmd("Runtime.evaluate", {"expression": f"location.hash = '#/{name}';"})
                    await asyncio.sleep(3.5)
                shot = await cmd("Page.captureScreenshot", {"format": "png"})
                data = base64.b64decode(shot["data"])
                out = os.path.join(ROOT, "data", f"ui-{name}.png")
                with open(out, "wb") as f:
                    f.write(data)
                print("wrote", out, len(data))
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:  # noqa: BLE001
            proc.kill()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
