"""
Desktop App Entry Point for Windows (.EXE) Packaging.
Starts the FastAPI audio backend and opens the studio in a native window.
"""
import os
import sys
import time
import socket
import threading
import webbrowser
import uvicorn

if getattr(sys, "frozen", False):
    exe_dir = os.path.dirname(os.path.abspath(sys.executable))
    os.chdir(exe_dir)
    os.environ["PATH"] = exe_dir + os.pathsep + os.environ.get("PATH", "")
    log_path = os.path.join(exe_dir, "aura_studio.log")
    if sys.stdout is None:
        sys.stdout = open(log_path, "a", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(log_path, "a", encoding="utf-8")

from backend.main import app


def _run_server():
    try:
        uvicorn.run(app, host="127.0.0.1", port=8765, log_config=None)
    except Exception as e:
        print(f"Server error: {e}", flush=True)


def _wait_for_port(host: str, port: int, timeout: float = 15.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.25)
    return False


if __name__ == "__main__":
    t = threading.Thread(target=_run_server, daemon=True)
    t.start()
    _wait_for_port("127.0.0.1", 8765, timeout=15.0)

    url = "http://127.0.0.1:8765"
    try:
        import webview
        webview.create_window("AURA Vocal Studio", url, width=1440, height=900)
        webview.start()
    except Exception:
        webbrowser.open(url)
        while True:
            time.sleep(1)
