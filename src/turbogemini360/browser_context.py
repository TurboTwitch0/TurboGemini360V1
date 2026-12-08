import os
import json
import shutil
import sqlite3
import tempfile
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional


def _chromium_base_paths() -> List[Path]:
    home = Path.home()
    candidates = [
        # Windows
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/User Data/Default",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/Edge/User Data/Default",
        Path(os.environ.get("LOCALAPPDATA", "")) / "BraveSoftware/Brave-Browser/User Data/Default",
        # macOS
        home / "Library/Application Support/Google/Chrome/Default",
        home / "Library/Application Support/Microsoft Edge/Default",
        home / "Library/Application Support/BraveSoftware/Brave-Browser/Default",
        # Linux
        home / ".config/google-chrome/Default",
        home / ".config/chromium/Default",
        home / ".config/microsoft-edge/Default",
        home / ".config/BraveSoftware/Brave-Browser/Default",
    ]
    return [p for p in candidates if p.exists()]


def _chrome_time_to_iso(chrome_ts: int) -> str:
    if not chrome_ts:
        return ""
    epoch_start = datetime(1601, 1, 1)
    return (epoch_start + timedelta(microseconds=chrome_ts)).isoformat()


def get_browser_history(limit: int = 25, query: Optional[str] = None) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    for profile_dir in _chromium_base_paths():
        history_db = profile_dir / "History"
        if not history_db.exists():
            continue
        with tempfile.NamedTemporaryFile(delete=False, suffix=".sqlite") as tmp:
            tmp_path = tmp.name
        try:
            shutil.copy2(history_db, tmp_path)
            conn = sqlite3.connect(tmp_path)
            cur = conn.cursor()
            if query:
                like = f"%{query}%"
                cur.execute(
                    """
                    SELECT url, title, visit_count, last_visit_time
                    FROM urls
                    WHERE url LIKE ? OR title LIKE ?
                    ORDER BY last_visit_time DESC
                    LIMIT ?
                    """,
                    (like, like, limit),
                )
            else:
                cur.execute(
                    """
                    SELECT url, title, visit_count, last_visit_time
                    FROM urls
                    ORDER BY last_visit_time DESC
                    LIMIT ?
                    """,
                    (limit,),
                )
            for url, title, visits, ts in cur.fetchall():
                results.append(
                    {
                        "source": str(profile_dir.parent.name),
                        "title": title or "(No Title)",
                        "url": url,
                        "visits": visits,
                        "last_visited": _chrome_time_to_iso(ts),
                    }
                )
            conn.close()
        except Exception as exc:
            results.append({"error": f"Failed reading {history_db}: {exc}"})
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
    return results[:limit]


def _walk_bookmarks(node: Dict[str, Any], folder: str = "") -> List[Dict[str, str]]:
    items: List[Dict[str, str]] = []
    node_type = node.get("type")
    if node_type == "url":
        items.append(
            {
                "folder": folder or "Root",
                "name": node.get("name", ""),
                "url": node.get("url", ""),
            }
        )
    elif "children" in node:
        next_folder = f"{folder}/{node.get('name', '')}".strip("/")
        for child in node["children"]:
            items.extend(_walk_bookmarks(child, next_folder))
    return items


def get_browser_bookmarks(query: Optional[str] = None, limit: int = 50) -> List[Dict[str, str]]:
    bookmarks: List[Dict[str, str]] = []
    for profile_dir in _chromium_base_paths():
        bm_file = profile_dir / "Bookmarks"
        if not bm_file.exists():
            continue
        try:
            data = json.loads(bm_file.read_text(encoding="utf-8"))
            roots = data.get("roots", {})
            for root_node in roots.values():
                if isinstance(root_node, dict):
                    bookmarks.extend(_walk_bookmarks(root_node))
        except Exception:
            continue

    if query:
        q = query.lower()
        bookmarks = [
            b for b in bookmarks if q in b["name"].lower() or q in b["url"].lower() or q in b["folder"].lower()
        ]
    return bookmarks[:limit]
