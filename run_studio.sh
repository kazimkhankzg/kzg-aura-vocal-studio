#!/usr/bin/env bash
set -e
echo "Starting AURA Vocal Studio on http://127.0.0.1:8765 ..."
python3 -m uvicorn backend.main:app --host 127.0.0.1 --port 8765
