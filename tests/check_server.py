"""Isolated checks for the local dashboard. Uses synthetic data and mocked adapters."""
import asyncio
import ctypes
import importlib.util
import sys
import types
from pathlib import Path
from html.parser import HTMLParser
from unittest.mock import AsyncMock, Mock, patch

from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
src = ROOT / "src/turbogemini360/server.py"


def module(name, **members):
    m = types.ModuleType(name)
    m.__dict__.update(members)
    sys.modules[name] = m
    return m


class App:
    def __init__(self, **kw):
        self.routes = {}

    def wrapper(self, path):
        def register(f):
            self.routes[path] = f
            return f
        return register

    middleware = wrapper
    post = wrapper

    def get(self, path, **kw):
        return self.wrapper(path)


class HTTPError(Exception):
    def __init__(self, status_code, detail):
        self.status_code = status_code
        self.detail = detail


class Response:
    def __init__(self, content, status_code=200, **kw):
        self.content = content
        self.status_code = status_code
        self.headers = {}


exceptions = {name: type(name, (Exception,), {}) for name in
              ("ConnectError", "TimeoutException", "HTTPStatusError")}
module("httpx", **exceptions)
module("fastapi", FastAPI=App, HTTPException=HTTPError, Request=object)
module("fastapi.responses", HTMLResponse=Response, JSONResponse=Response, StreamingResponse=Response, Response=Response)
module("testpkg", __path__=[])
module("testpkg.agent", DEFAULT_MODEL='qwen2.5vl:3b', run_local_agent=AsyncMock())
module("testpkg.browser_context", get_browser_bookmarks=Mock(), get_browser_history=Mock())
module("testpkg.computer_use", capture_screen_jpeg=Mock(return_value=b'jpeg'))
module("testpkg.gmail_sync", fetch_gmail_updates=Mock())
module("testpkg.model_readiness", check_model_readiness=AsyncMock())
spec = importlib.util.spec_from_file_location("testpkg.server", src)
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)
assert {'/', '/api/task', '/screen.mjpeg', '/api/screen.jpg', '/api/model-status', '/api/gmail', '/api/history', '/api/bookmarks'}.issubset(server.app.routes)
schema = server.TaskRequest(prompt="do thing")
assert schema.require_approval is True
try:
    server.TaskRequest(prompt="do thing", require_approval="false")
    raise AssertionError("string approval accepted")
except ValidationError:
    pass
html = server.dashboard()
class DashboardElements(HTMLParser):
    def __init__(self):
        super().__init__()
        self.controls = {}
        self.sources = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if 'id' in attributes:
            self.controls[attributes['id']] = attributes
        if 'src' in attributes:
            self.sources.append(attributes['src'])


elements = DashboardElements()
elements.feed(html)
assert elements.controls['model']['value'] == server.DEFAULT_MODEL
assert 'checked' in elements.controls['confirm']
assert {'run', 'cancel', 'preview-toggle', 'check-model'}.issubset(elements.controls)
assert '/screen.mjpeg' not in elements.sources and '/api/screen.jpg' not in elements.sources
assert '__DEFAULT_MODEL__' not in html
server.capture_screen_jpeg.assert_not_called()
assert server.screen_frame().content == b'jpeg'
server.capture_screen_jpeg.assert_called_once_with()
with patch.object(server, 'capture_screen_jpeg', side_effect=OSError('Capture denied')):
    try:
        server.screen_frame()
        raise AssertionError('Expected a screen capture error')
    except HTTPError as exc:
        assert exc.status_code == 503
assert next(server.stream_screen().content) == b"--frame\r\nContent-Type: image/jpeg\r\n\r\njpeg\r\n"
server.api_gmail("filter")
server.fetch_gmail_updates.assert_called_once_with(query="filter")
server.api_history()
server.get_browser_history.assert_called_once_with(limit=25, query=None)
server.api_bookmarks("match", 4)
server.get_browser_bookmarks.assert_called_once_with(query="match", limit=4)


def req(host="127.0.0.1", headers=None, path="/api/task", method="POST", peer="127.0.0.1"):
    return types.SimpleNamespace(
        is_disconnected=AsyncMock(return_value=False),
        url=types.SimpleNamespace(hostname=host, path=path),
        headers=headers or {},
        base_url="http://%s:3600/" % host,
        method=method,
        client=types.SimpleNamespace(host=peer),
    )


async def checks():
    server.check_model_readiness.return_value = {"status": "ready", "model": "fixture-vision", "message": "Ready"}
    assert (await server.model_status("fixture-vision"))["status"] == "ready"
    server.check_model_readiness.assert_awaited_once_with("fixture-vision")
    local = req()
    next_req = AsyncMock(return_value=Response("ok"))
    assert (await server.local_dashboard(local, next_req)).status_code == 200
    same = req(headers={"origin":"http://127.0.0.1:3600","sec-fetch-site":"same-origin"})
    assert (await server.local_dashboard(same, next_req)).status_code == 200
    for u in [req(host="elsewhere"), req(peer="192.0.2.1"), req(headers={"origin":"http://evil.test"}),
              req(headers={"sec-fetch-site":"cross-site"}),req(headers={"sec-fetch-site":"same-site"})]:
        assert (await server.local_dashboard(u, next_req)).status_code == 403

    async def run(prompt, model, approve_action):
        result = await approve_action("press", {"key": "tab"}, "Open field")
        return {"answer": "ok" if result else "denied", "steps": []}

    with patch.object(server, "run_local_agent", run), patch.object(server, "_confirm_windows_action", return_value=False) as box:
        out = await server.api_task(schema, local)
        assert out == {"answer":"denied","steps":[]}
        box.assert_called_once_with("press", {"key":"tab"}, "Open field")
        automatic = server.TaskRequest(prompt="go", require_approval=False)
        assert (await server.api_task(automatic, local))["answer"] == "ok"
        assert box.call_count == 1
        local.is_disconnected.return_value = True
        assert (await server.api_task(automatic, local))["answer"] == "denied"
        local.is_disconnected.return_value = False
        box.return_value = True
        assert (await server.api_task(schema, local))["answer"] == "ok"
        box.side_effect = OSError("UI unavailable")
        assert (await server.api_task(schema, local))["answer"] == "denied"

    async with server.desktop_lock:
        try:
            await server.api_task(schema, local)
            raise AssertionError("Concurrent request accepted")
        except HTTPError as e:
            assert e.status_code == 409
    with patch.object(server, "run_local_agent", AsyncMock(side_effect=server.httpx.ConnectError())):
        try:
            await server.api_task(schema, local)
            raise AssertionError("Expected local Ollama connection error")
        except HTTPError as e:
            assert e.status_code == 503
        assert not server.desktop_lock.locked()


asyncio.run(checks())

# Validate native responses and focus handling using fake win32 calls.
ui = Mock()
def pointer(p):
    p._obj.x, p._obj.y = 10, 20
    return 1
ui.GetCursorPos.side_effect = pointer
ui.GetForegroundWindow.return_value = 12345
ui.MessageBoxW.return_value = 6
with patch.object(server.os, "name", "nt"), patch.object(server.ctypes, "WinDLL", return_value=ui, create=True), patch.object(server.time, "sleep"):
    assert server._confirm_windows_action("scroll", {"clicks":2}, "Page scrolls") is True
    ui.SetCursorPos.assert_called_once_with(10,20)
    owner, body, title, flags = ui.MessageBoxW.call_args.args
    assert '"clicks": 2' in body and "Page scrolls" in body and flags & 0x100
    ui.GetForegroundWindow.side_effect = [12345] + [9] * 12
    assert not server._confirm_windows_action("type", {"text":"example"}, "word visible")
    ui.GetForegroundWindow.side_effect = None
    ui.MessageBoxW.return_value = 7
    assert not server._confirm_windows_action("type", {"text":"example"}, "word visible")

print("Passed: routes, request validation, approval/auto/reject/focus/cursor/disconnect, concurrency, HTTP errors, MJPEG, origin/host handling, context routes, HTML defaults.")
