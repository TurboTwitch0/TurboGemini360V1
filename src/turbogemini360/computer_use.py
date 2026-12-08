import io
import base64
from typing import Tuple, Dict, Any

import mss
import pyautogui
from PIL import Image

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.25


def capture_screen_jpeg(quality: int = 65, scale: float = 0.75) -> bytes:
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        raw = sct.grab(monitor)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        if scale != 1.0:
            img = img.resize((int(img.width * scale), int(img.height * scale)), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality)
        return buf.getvalue()


def capture_screen_base64() -> str:
    return base64.b64encode(capture_screen_jpeg()).decode("utf-8")


def get_screen_size() -> Tuple[int, int]:
    size = pyautogui.size()
    return size.width, size.height


def execute_desktop_action(action: str, params: Dict[str, Any]) -> str:
    if action == "click":
        x, y = int(params["x"]), int(params["y"])
        pyautogui.click(x, y)
        return f"Clicked at ({x}, {y})"
    if action == "type":
        text = str(params["text"])
        pyautogui.write(text, interval=0.02)
        return f"Typed {len(text)} characters"
    if action == "press":
        key = str(params["key"])
        pyautogui.press(key)
        return f"Pressed key '{key}'"
    if action == "hotkey":
        keys = params.get("keys", [])
        pyautogui.hotkey(*keys)
        return f"Pressed hotkey {'+'.join(keys)}"
    if action == "scroll":
        clicks = int(params.get("clicks", -300))
        pyautogui.scroll(clicks)
        return f"Scrolled {clicks}"
    return f"Unknown action: {action}"
