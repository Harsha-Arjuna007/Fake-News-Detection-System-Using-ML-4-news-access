#!/usr/bin/env bash
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

VENV_DIR="$SCRIPT_DIR/.venv"
VENV_PY="$VENV_DIR/bin/python"
MARKER_FILE="$SCRIPT_DIR/.installed_ok"

echo "============================================================================"
echo "  The Bharat - Fake News Detection System Using Machine Learning"
echo "============================================================================"
echo

if [ ! -x "$VENV_PY" ]; then
  echo "[ERROR] Virtual environment not found."
  echo "        Please run ./install.sh first to complete automatic setup."
  exit 1
fi

if [ ! -f "$MARKER_FILE" ]; then
  echo "[WARN] Installation marker (.installed_ok) missing. Running quick library check..."
  if ! "$VENV_PY" -c "import flask, sklearn, feedparser, requests, bs4" >/dev/null 2>&1; then
    echo "[ERROR] Required packages are missing. Please run ./install.sh first."
    exit 1
  fi
fi

# Activate virtual environment
# shellcheck source=/dev/null
source "$VENV_DIR/bin/activate"

echo "[INFO] Starting The Bharat web server..."
echo "[INFO] Your default web browser will open automatically once ready."
echo "[INFO] Press CTRL+C to stop the server."
echo

exec "$VENV_PY" "$SCRIPT_DIR/setup_check.py" --run-server
