"""
Desktop App Entry Point for Windows (.EXE) Packaging.
Starts the FastAPI audio backend and opens the studio in a native window (or default browser).
"""
import os
import sys
import time
import threading
import webbrowser
import uvicorn

from backend.main import app


def _run_server():
    uvicorn.run(app, host="127.0.0.1", port=8765, log_level="warning")


if __name__ == "__main__":
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(os.path.abspath(sys.executable))
        os.chdir(exe_dir)
        # Ensure bundled ffmpeg.exe in exe_dir is found first
        os.environ["PATH"] = exe_dir + os.pathsep + os.environ.get("PATH", "")

    t = threading.Thread(target=_run_server, daemon=True)
    t.start()
    time.sleep(1.5)

    url = "http://127.0.0.1:8765"
    try:
        import webview  # Native desktop window via pywebview
        webview.create_window("AURA Vocal Studio", url, width=1440, height=900)
        webview.start()
    except Exception:
        webbrowser.open(url)
        print(f"AURA Vocal Studio running at {url}. Close this window to quit.")
        while True:
            time.sleep(1)
