import time
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel

from .agent import run_local_agent
from .computer_use import capture_screen_jpeg
from .gmail_sync import fetch_gmail_updates
from .browser_context import get_browser_history, get_browser_bookmarks

app = FastAPI(title="TurboGemini360 Local Agent")


class TaskRequest(BaseModel):
    prompt: str
    model: str = "qwen2.5:7b"


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return """<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <title>TurboGemini360 — Local Computer-Use AI</title>
  <style>
    body { font-family: system-ui, sans-serif; background: #0b0f19; color: #e5e7eb; margin: 0; padding: 24px; }
    .grid { display: grid; grid-template-columns: 1.4fr 1fr; gap: 20px; max-width: 1400px; margin: auto; }
    .card { background: #111827; border: 1px solid #1f2937; border-radius: 12px; padding: 16px; }
    img { width: 100%; border-radius: 8px; border: 1px solid #374151; }
    textarea, input { width: 100%; background: #030712; color: #f9fafb; border: 1px solid #374151; border-radius: 8px; padding: 10px; box-sizing: border-box; }
    button { margin-top: 10px; background: #2563eb; color: #fff; border: 0; padding: 10px 16px; border-radius: 8px; cursor: pointer; font-weight: 600; }
    pre { white-space: pre-wrap; background: #030712; padding: 12px; border-radius: 8px; max-height: 360px; overflow: auto; font-size: 13px; }
  </style>
</head>
<body>
  <h2>TurboGemini360 — Local AI &amp; Shared Computer Dashboard</h2>
  <div class="grid">
    <div class="card">
      <h3>Live Shared Screen</h3>
      <img src="/screen.mjpeg" alt="Shared Screen Stream" />
    </div>
    <div class="card">
      <h3>Run Local Agent (Ollama)</h3>
      <input id="model" value="qwen2.5:7b" placeholder="Ollama model name" />
      <textarea id="prompt" rows="4" placeholder="e.g. Check my Gmail for updates from today and cross-check my recent browser history."></textarea>
      <button onclick="runTask()">Run Task</button>
      <h4>Output</h4>
      <pre id="output">Ready.</pre>
    </div>
  </div>
  <script>
    async function runTask() {
      const out = document.getElementById('output');
      out.textContent = 'Running local agent...';
      const res = await fetch('/api/task', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
          prompt: document.getElementById('prompt').value,
          model: document.getElementById('model').value
        })
      });
      out.textContent = JSON.stringify(await res.json(), null, 2);
    }
  </script>
</body>
</html>"""


@app.get("/screen.mjpeg")
def stream_screen():
    def frames():
        while True:
            jpg = capture_screen_jpeg()
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            time.sleep(0.35)

    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame")


@app.post("/api/task")
async def api_task(req: TaskRequest):
    return await run_local_agent(req.prompt, model=req.model)


@app.get("/api/gmail")
def api_gmail(q: str = "newer_than:2d"):
    return fetch_gmail_updates(query=q)


@app.get("/api/history")
def api_history(q: str = "", limit: int = 25):
    return get_browser_history(limit=limit, query=q or None)


@app.get("/api/bookmarks")
def api_bookmarks(q: str = "", limit: int = 50):
    return get_browser_bookmarks(query=q or None, limit=limit)
