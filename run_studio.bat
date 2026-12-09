@echo off
title AURA Vocal Studio - AI Audio Enhancement & Mastering
echo ======================================================
echo   AURA VOCAL STUDIO - Starting Local Server...
echo ======================================================
where ffmpeg >nul 2>nul
if %errorlevel% neq 0 (
    echo [WARNING] FFmpeg not found in PATH. Please install FFmpeg or place ffmpeg.exe in this folder.
)
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8765
pause
