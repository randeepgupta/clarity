"""Native macOS desktop window launcher for Clarity (Cocoa + WKWebView via pywebview)."""
from __future__ import annotations

import os
import threading
import time
import urllib.request

import uvicorn


DEFAULT_HOST = os.environ.get("CLARITY_HOST", "127.0.0.1")
DEFAULT_PORT = int(os.environ.get("CLARITY_PORT", "8765"))
BASE_URL = f"http://{DEFAULT_HOST}:{DEFAULT_PORT}"


def is_server_healthy(timeout: float = 0.6) -> bool:
    try:
        with urllib.request.urlopen(f"{BASE_URL}/api/health", timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def start_embedded_server() -> None:
    """Fallback embedded server when the launchd background daemon is not running."""
    from .main import create_app

    app = create_app()
    cfg = uvicorn.Config(app, host=DEFAULT_HOST, port=DEFAULT_PORT, log_level="warning")
    server = uvicorn.Server(cfg)
    thread = threading.Thread(target=server.run, name="clarity-embedded-api", daemon=True)
    thread.start()
    for _ in range(50):
        if is_server_healthy(timeout=0.4):
            return
        time.sleep(0.1)


def _set_macos_app_title() -> None:
    try:
        from Foundation import NSBundle  # type: ignore

        bundle = NSBundle.mainBundle()
        if bundle:
            info = bundle.localizedInfoDictionary() or bundle.infoDictionary()
            if info is not None:
                info["CFBundleName"] = "Clarity"
                info["CFBundleDisplayName"] = "Clarity"
    except Exception:
        pass


def main() -> None:
    _set_macos_app_title()

    if not is_server_healthy():
        start_embedded_server()

    import webview  # type: ignore

    webview.create_window(
        title="Clarity",
        url=BASE_URL,
        width=1180,
        height=840,
        min_size=(760, 560),
        text_select=True,
    )
    webview.start()


if __name__ == "__main__":
    main()
