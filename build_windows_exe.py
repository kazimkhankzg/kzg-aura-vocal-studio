"""
Helper script to build AURA_Vocal_Studio.exe on Windows using PyInstaller.
Run: python build_windows_exe.py
"""
import subprocess
import sys


def main():
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--onedir",
        "--windowed",
        "--name", "AURA_Vocal_Studio",
        "--add-data", "frontend;frontend",
        "--add-data", "backend;backend",
        "--hidden-import", "uvicorn.logging",
        "--hidden-import", "uvicorn.loops",
        "--hidden-import", "uvicorn.loops.auto",
        "--hidden-import", "uvicorn.protocols",
        "--hidden-import", "uvicorn.protocols.http",
        "--hidden-import", "uvicorn.protocols.http.auto",
        "--hidden-import", "uvicorn.lifespan.on",
        "desktop_launcher.py",
    ]
    print("Running:", " ".join(cmd))
    subprocess.run(cmd, check=True)
    print("\nBuild complete! See dist/AURA_Vocal_Studio/AURA_Vocal_Studio.exe")
    print("Tip: Copy ffmpeg.exe and ffprobe.exe into dist/AURA_Vocal_Studio/ for zero-dependency portability.")


if __name__ == "__main__":
    main()
