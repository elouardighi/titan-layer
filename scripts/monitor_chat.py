#!/usr/bin/env python3
"""
TITAN LAYER - OpenCode chat bridge for the phone monitor.

The desktop app owns a background OpenCode service with an authenticated HTTP
API.  The bundled CLI (``opencode-cli.exe api ...``) knows how to reach and
authenticate to it, so that is what we shell out to: no tokens are copied, no
private endpoint is hard-coded, and it keeps working across service restarts.

Reads are trimmed hard: raw tool outputs can be hundreds of KB per message and
a phone does not need them.  We keep the text, a short reasoning tail and one
line per tool call.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time

CANDIDATES = [
    os.environ.get("OPENCODE_CLI", ""),
    r"C:\Users\SAKISAKI\AppData\Local\Programs\ai.opencode.desktop\resources\opencode-cli.exe",
    shutil.which("opencode") or "",
]
CLI = next((c for c in CANDIDATES if c and os.path.isfile(c)), "")


class ChatError(RuntimeError):
    pass


def _run(method: str, path: str, params: list[str] | None = None,
         body: dict | None = None, timeout: float = 30.0) -> dict:
    if not CLI:
        raise ChatError("opencode CLI not found")
    cmd = [CLI, "api", method.upper(), path]
    for p in params or []:
        cmd += ["--param", p]
    if body is not None:
        cmd += ["--data", json.dumps(body, ensure_ascii=False)]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=timeout,
                           encoding="utf-8", errors="replace",
                           creationflags=0x08000000)
    except (OSError, subprocess.SubprocessError) as e:
        raise ChatError(f"cli failed: {e}") from e
    out = (r.stdout or "").strip()
    if not out:
        raise ChatError(f"no output (rc={r.returncode}) {r.stderr.strip()[:300]}")
    try:
        data = json.loads(out)
    except ValueError as e:
        raise ChatError(f"bad json: {out[:300]}") from e
    if r.returncode != 0 and isinstance(data, dict) and "error" not in data:
        raise ChatError(f"rc={r.returncode} {out[:300]}")
    if isinstance(data, dict) and data.get("error"):
        raise ChatError(str(data["error"])[:400])
    return data


def _data(payload: dict):
    if isinstance(payload, dict) and "data" in payload:
        return payload["data"]
    return payload


# ---------------------------------------------------------------------------
# sessions
# ---------------------------------------------------------------------------
def sessions(limit: int = 14) -> list[dict]:
    rows = _data(_run("get", "/api/session", [f"limit={limit}"]))
    if not isinstance(rows, list):
        return []
    active = {}
    try:
        active = _data(_run("get", "/api/session/active")) or {}
    except ChatError:
        active = {}
    out = []
    for s in rows:
        if not isinstance(s, dict) or not str(s.get("id", "")).startswith("ses"):
            continue
        loc = s.get("location") or {}
        out.append({
            "id": s.get("id"),
            "title": (s.get("title") or "untitled")[:90],
            "dir": (loc.get("directory") or "")[-60:],
            "updated": ((s.get("time") or {}).get("updated") or 0) / 1000.0,
            "agent": s.get("agent"),
            "model": ((s.get("model") or {}).get("id") or ""),
            "busy": bool(active.get(s.get("id"))),
        })
    out.sort(key=lambda x: x["updated"], reverse=True)
    return out


def active_map() -> dict:
    try:
        m = _data(_run("get", "/api/session/active")) or {}
        return m if isinstance(m, dict) else {}
    except ChatError:
        return {}


# ---------------------------------------------------------------------------
# messages
# ---------------------------------------------------------------------------
def _short(text: str, n: int) -> str:
    text = (text or "").strip()
    if len(text) <= n:
        return text
    return text[:n].rstrip() + "…"


def _tool_line(part: dict) -> dict:
    state = part.get("state") or {}
    inp = state.get("input") or {}
    name = part.get("name") or part.get("tool") or "tool"
    brief = ""
    if isinstance(inp, dict):
        for k in ("command", "description", "filePath", "path", "pattern", "url", "query", "prompt"):
            v = inp.get(k)
            if isinstance(v, str) and v.strip():
                brief = v
                break
    status = state.get("status") or ""
    err = ""
    if status in ("error", "failed"):
        err = _short(str(state.get("output") or state.get("error") or ""), 160)
    return {"name": str(name)[:24], "status": status, "brief": _short(brief.replace("\n", " "), 120),
            "err": err}


def _trim(msg: dict) -> dict | None:
    typ = msg.get("type")
    t = ((msg.get("time") or {}).get("created") or 0) / 1000.0
    if typ == "user":
        return {"role": "user", "t": t, "text": _short(msg.get("text") or "", 6000)}
    if typ == "compaction":
        return {"role": "system", "t": t, "text": "context compacted: " +
                _short(str(msg.get("summary") or ""), 300)}
    if typ != "assistant":
        return None
    texts, think = [], []
    tools: list[dict] = []
    for p in msg.get("content") or []:
        if not isinstance(p, dict):
            continue
        kind = p.get("type")
        if kind == "text":
            texts.append(p.get("text") or "")
        elif kind == "reasoning":
            think.append(p.get("text") or "")
        elif kind == "tool":
            tools.append(_tool_line(p))
    items = {
        "role": "assistant",
        "t": t,
        "text": _short("\n".join(x for x in texts if x), 6000),
        "think": _short(" ".join(x for x in think if x), 600),
        "tools": tools[-10:],
        "model": ((msg.get("model") or {}).get("id") or ""),
        "finish": msg.get("finish") or "",
        "running": not msg.get("finish") and not msg.get("time", {}).get("completed"),
    }
    if not (items["text"] or items["think"] or items["tools"]):
        return None
    return items


_CACHE: dict[tuple, tuple[float, dict]] = {}
_CACHE_LOCK = threading.Lock()


def state(session_id: str, limit: int = 16, force: bool = False) -> dict:
    key = (session_id, limit)
    now = time.time()
    with _CACHE_LOCK:
        hit = _CACHE.get(key)
        if hit and not force and now - hit[0] < 1.5:
            return hit[1]
    raw = _data(_run("get", f"/api/session/{session_id}/message",
                     [f"limit={max(limit, 12)}", "order=asc"]))
    msgs = raw if isinstance(raw, list) else (raw.get("messages") if isinstance(raw, dict) else [])
    items = []
    for m in msgs[-limit:]:
        if isinstance(m, dict):
            t = _trim(m)
            if t:
                items.append(t)
    pending = []
    try:
        pres = _data(_run("get", f"/api/session/{session_id}/permission")) or []
        for p in pres if isinstance(pres, list) else []:
            pending.append({"id": p.get("id"), "action": p.get("action"),
                            "resources": [str(r)[:120] for r in (p.get("resources") or [])][:5],
                            "message": _short(str(p.get("message") or ""), 200)})
    except ChatError:
        pass
    busy = bool(active_map().get(session_id))
    result = {"sid": session_id, "items": items, "pending": pending, "busy": busy,
              "ts": time.time(), "error": None}
    with _CACHE_LOCK:
        _CACHE[key] = (now, result)
    return result


def send(session_id: str, text: str, delivery: str = "queue") -> dict:
    text = (text or "").strip()
    if not text:
        raise ChatError("empty message")
    body = {"text": text, "delivery": delivery if delivery in ("steer", "queue") else "queue"}
    return _data(_run("post", f"/api/session/{session_id}/prompt", body=body, timeout=40))


def interrupt(session_id: str) -> dict:
    return _data(_run("post", f"/api/session/{session_id}/interrupt", timeout=30))


def permission_reply(session_id: str, request_id: str, decision: str) -> dict:
    if decision not in ("once", "always", "reject"):
        raise ChatError("bad decision")
    return _data(_run("post", f"/api/session/{session_id}/permission/{request_id}/reply",
                      body={"decision": decision}, timeout=30))
