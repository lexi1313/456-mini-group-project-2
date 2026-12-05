#!/usr/bin/env sh
# No-Docker setup for macOS / Linux: creates a venv, installs deps, runs the app
# on http://localhost:8000. The database is created and seeded on first start.
set -e
cd "$(dirname "$0")"

PY=python3
command -v "$PY" >/dev/null 2>&1 || PY=python

if [ ! -d .venv ]; then
  "$PY" -m venv .venv
fi
. .venv/bin/activate
python -m pip install --upgrade pip >/dev/null
python -m pip install -r requirements.txt

echo "Starting JABA Inventory Tracker on http://localhost:8000 (Ctrl+C to stop)"
python run.py
