import os
import json
from typing import List, Dict, Any
import httpx

from .gmail_sync import fetch_gmail_updates
from .browser_context import get_browser_history, get_browser_bookmarks
from .computer_use import execute_desktop_action, get_screen_size

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_gmail_updates",
            "description": "Search the user's Gmail for recent updates or matching emails.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Gmail search query, e.g. 'newer_than:2d'"},
                    "max_results": {"type": "integer", "default": 10},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_browser_history",
            "description": "Read recent browser history from Chrome/Edge/Brave.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Optional keyword filter"},
                    "limit": {"type": "integer", "default": 20},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_browser_bookmarks",
            "description": "Search the user's saved browser bookmarks.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Optional keyword filter"},
                    "limit": {"type": "integer", "default": 30},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "desktop_action",
            "description": "Control the shared computer (click, type, press, hotkey, scroll).",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["click", "type", "press", "hotkey", "scroll"]},
                    "params": {"type": "object"},
                },
                "required": ["action", "params"],
            },
        },
    },
]


def _run_tool(name: str, args: Dict[str, Any]) -> Any:
    if name == "search_gmail_updates":
        return fetch_gmail_updates(query=args.get("query", "newer_than:2d"), max_results=args.get("max_results", 10))
    if name == "read_browser_history":
        return get_browser_history(limit=args.get("limit", 20), query=args.get("query"))
    if name == "read_browser_bookmarks":
        return get_browser_bookmarks(query=args.get("query"), limit=args.get("limit", 30))
    if name == "desktop_action":
        return execute_desktop_action(args["action"], args.get("params", {}))
    return {"error": f"Unknown tool {name}"}


async def run_local_agent(prompt: str, model: str = DEFAULT_MODEL, max_steps: int = 6) -> Dict[str, Any]:
    w, h = get_screen_size()
    messages: List[Dict[str, Any]] = [
        {
            "role": "system",
            "content": (
                f"You are TurboGemini360, a local AI agent running on the user's computer ({w}x{h} screen). "
                "You can search Gmail updates, inspect browser history and bookmarks, and perform desktop actions."
            ),
        },
        {"role": "user", "content": prompt},
    ]
    trace: List[Dict[str, Any]] = []

    async with httpx.AsyncClient(timeout=120.0) as client:
        for _ in range(max_steps):
            resp = await client.post(
                f"{OLLAMA_URL}/api/chat",
                json={"model": model, "messages": messages, "tools": TOOLS, "stream": False},
            )
            resp.raise_for_status()
            msg = resp.json()["message"]
            messages.append(msg)

            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                return {"answer": msg.get("content", ""), "steps": trace}

            for call in tool_calls:
                fn = call["function"]["name"]
                raw_args = call["function"].get("arguments", {})
                args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                result = _run_tool(fn, args)
                trace.append({"tool": fn, "args": args, "result": result})
                messages.append({"role": "tool", "content": json.dumps(result, default=str)})

    return {"answer": "Reached max agent steps.", "steps": trace}
