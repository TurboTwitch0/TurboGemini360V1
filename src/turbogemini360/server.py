import asyncio
import ctypes
import json
import os
import time
from ctypes import wintypes
from html import escape

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, StrictBool

from .agent import DEFAULT_MODEL, run_local_agent
from .browser_context import get_browser_bookmarks, get_browser_history
from .computer_use import capture_screen_jpeg
from .gmail_sync import fetch_gmail_updates

app = FastAPI(title="TurboGemini360 Local Agent")
desktop_lock = asyncio.Lock()


class TaskRequest(BaseModel):
    prompt: str
    model: str = DEFAULT_MODEL
    require_approval: StrictBool = True


@app.middleware("http")
async def local_dashboard(request: Request, call_next):
    # run.py binds to loopback. Check Host as well to reject DNS rebinding.
    peer = request.client
    if (peer is None or peer.host not in {"127.0.0.1", "::1"}
            or request.url.hostname not in {"127.0.0.1", "localhost", "::1"}):
        return JSONResponse({"detail": "Use the loopback dashboard."}, status_code=403)

    if request.url.path != "/" or request.method != "GET":
        origin = request.headers.get("origin")
        site = request.headers.get("sec-fetch-site")
        if (origin and origin != str(request.base_url).rstrip("/")) or site in {
            "cross-site", "same-site"
        }:
            return JSONResponse({"detail": "Open the dashboard directly."}, status_code=403)

    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    return response


def _confirm_windows_action(action: str, params: dict, expected: str) -> bool:
    """Show the exact proposed action on the interactive Windows desktop."""
    if os.name != "nt":
        return False

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.MessageBoxW.argtypes = [
        wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT,
    ]
    user32.MessageBoxW.restype = ctypes.c_int
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
    user32.GetCursorPos.restype = wintypes.BOOL
    user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
    user32.SetCursorPos.restype = wintypes.BOOL

    target = user32.GetForegroundWindow()
    if not target:
        return False

    # Scrolling acts at the pointer; clicking Yes must not change that location.
    pointer = wintypes.POINT()
    if action == "scroll" and not user32.GetCursorPos(ctypes.byref(pointer)):
        return False

    details = json.dumps({"action": action, "params": params}, ensure_ascii=True, indent=2)
    effect = json.dumps(expected, ensure_ascii=True)
    text = f"Allow this desktop action?\n\n{details}\n\nExpected change\n{effect}"
    if action == "scroll":
        text += f"\n\nScroll position on the desktop: ({pointer.x}, {pointer.y})"

    # Ownerless so a hung target app cannot be disabled by this prompt.
    # MB_YESNO | MB_ICONQUESTION | MB_DEFBUTTON2 (No) | MB_SETFOREGROUND | MB_TOPMOST
    flags = 0x04 | 0x20 | 0x100 | 0x10000 | 0x40000
    if user32.MessageBoxW(None, text, "TurboGemini360 — Review desktop action", flags) != 6:
        return False

    # Give Windows a moment to reactivate the target. Never force focus.
    for _ in range(12):
        if user32.GetForegroundWindow() == target:
            if action == "scroll" and not user32.SetCursorPos(pointer.x, pointer.y):
                return False
            return user32.GetForegroundWindow() == target
        time.sleep(0.05)
    return False


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>TurboGemini360 — Local Computer-Use AI</title>
  <style>
    body { font-family: system-ui, sans-serif; background: #0b0f19; color: #e5e7eb; margin: 0; padding: 24px; }
    .grid { display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr); gap: 20px; max-width: 1400px; margin: auto; }
    .card { background: #111827; border: 1px solid #1f2937; border-radius: 12px; padding: 16px; }
    img { width: 100%; border-radius: 8px; border: 1px solid #374151; box-sizing: border-box; }
    label { display: block; margin-top: 12px; }
    textarea, input[type=text] { width: 100%; background: #030712; color: #f9fafb; border: 1px solid #374151; border-radius: 8px; padding: 10px; box-sizing: border-box; }
    button { margin-top: 10px; background: #2563eb; color: #fff; border: 0; padding: 10px 16px; border-radius: 8px; cursor: pointer; font-weight: 600; }
    button:disabled { opacity: .6; cursor: default; }
    pre { white-space: pre-wrap; overflow-wrap: anywhere; background: #030712; padding: 12px; border-radius: 8px; max-height: 360px; overflow: auto; font-size: 13px; }
    @media (max-width: 760px) { .grid { grid-template-columns: minmax(0, 1fr); } }
  </style>
</head>
<body>
  <h2>TurboGemini360 — Local AI &amp; Shared Computer Dashboard</h2>
  <div class="grid">
    <section class="card">
      <h3>Live Shared Screen</h3>
      <img src="/screen.mjpeg" alt="Live view of the primary screen">
    </section>
    <section class="card">
      <h3>Run Local Agent (Ollama)</h3>
      <form id="task">
        <label for="model">Local vision model</label>
        <input id="model" type="text" value="__DEFAULT_MODEL__" required>
        <label for="prompt">Task</label>
        <textarea id="prompt" rows="4" required></textarea>
        <label><input id="confirm" type="checkbox" checked autocomplete="off"> Confirm each desktop action</label>
        <p>Clear the checkbox to run this task automatically. After selecting Run, you have five seconds to bring the target app to the front on the primary screen.</p>
        <button id="run" type="submit">Run task</button>
      </form>
      <h4>Output</h4>
      <pre id="output" aria-live="polite">Ready.</pre>
    </section>
  </div>
  <script>
    const form = document.getElementById('task');
    const button = document.getElementById('run');
    const confirmAction = document.getElementById('confirm');
    const output = document.getElementById('output');
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (button.disabled) return;
      const task = {
        prompt: document.getElementById('prompt').value.trim(),
        model: document.getElementById('model').value.trim(),
        require_approval: confirmAction.checked
      };
      if (!task.prompt || !task.model) {
        output.textContent = 'Enter a task and a local vision model.';
        return;
      }
      button.disabled = confirmAction.disabled = true;
      try {
        const startAt = Date.now() + 5000;
        while (Date.now() < startAt) {
          const remaining = Math.ceil((startAt - Date.now()) / 1000);
          output.textContent = 'Switch to the target app. Capture starts in ' + remaining + ' s.';
          await new Promise(resolve => setTimeout(resolve, 250));
        }
        output.textContent = task.require_approval
          ? 'Running. Review each desktop action in the Windows dialog.'
          : 'Running with automatic desktop actions for this task.';
        const res = await fetch('/api/task', {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify(task)
        });
        const data = await res.json();
        output.textContent = JSON.stringify(res.ok ? data : data.detail, null, 2);
      } catch (err) {
        output.textContent = String(err);
      } finally {
        confirmAction.checked = true;
        button.disabled = confirmAction.disabled = false;
      }
    });
  </script>
</body>
</html>""".replace("__DEFAULT_MODEL__", escape(DEFAULT_MODEL, quote=True))


@app.get("/screen.mjpeg")
def stream_screen():
    def frames():
        while True:
            jpg = capture_screen_jpeg()
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            time.sleep(0.35)

    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame")


@app.post("/api/task")
async def api_task(req: TaskRequest, request: Request):
    if not req.prompt.strip() or not req.model.strip():
        raise HTTPException(422, "Enter a task and a local vision model.")
    if desktop_lock.locked():
        raise HTTPException(409, "Another task is using the desktop.")

    async def approve_action(action: str, params: dict, expected: str) -> bool:
        if await request.is_disconnected():
            return False
        if not req.require_approval:
            return True
        try:
            allowed = await asyncio.to_thread(_confirm_windows_action, action, params, expected)
        except OSError:
            return False
        return allowed and not await request.is_disconnected()

    async with desktop_lock:
        try:
            return await run_local_agent(req.prompt, model=req.model, approve_action=approve_action)
        except httpx.ConnectError as exc:
            raise HTTPException(503, "Cannot connect to the local Ollama server.") from exc
        except httpx.TimeoutException as exc:
            raise HTTPException(504, "The local Ollama request timed out.") from exc
        except httpx.HTTPStatusError as exc:
            try:
                detail = exc.response.json().get("error")
            except (AttributeError, ValueError):
                detail = None
            raise HTTPException(502, detail or "Ollama rejected the request.") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc


@app.get("/api/gmail")
def api_gmail(q: str = "newer_than:2d"):
    return fetch_gmail_updates(query=q)


@app.get("/api/history")
def api_history(q: str = "", limit: int = 25):
    return get_browser_history(limit=limit, query=q or None)


@app.get("/api/bookmarks")
def api_bookmarks(q: str = "", limit: int = 50):
    return get_browser_bookmarks(query=q or None, limit=limit)
