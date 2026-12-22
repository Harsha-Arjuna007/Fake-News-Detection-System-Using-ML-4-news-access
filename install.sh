#!/usr/bin/env bash
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

LOG_FILE="$SCRIPT_DIR/install_log.txt"
VENV_DIR="$SCRIPT_DIR/.venv"
VENV_PY="$VENV_DIR/bin/python"
MARKER_FILE="$SCRIPT_DIR/.installed_ok"

rm -f "$MARKER_FILE"
{
  echo "============================================================================"
  echo "  The Bharat - Installation Log ($(date))"
  echo "============================================================================"
} > "$LOG_FILE"

echo "============================================================================"
echo "  The Bharat - Fake News Detection System Using Machine Learning"
echo "  Automatic Installer for macOS & Linux"
echo "============================================================================"
echo "  Note: Existing Python installations will NOT be uninstalled or modified."
echo

fail() {
  echo
  echo "============================================================================"
  echo "  INSTALLATION FAILED - Check the error above and install_log.txt"
  echo "============================================================================"
  exit 1
}

# 1. Check Internet Connectivity
echo "[1/7] Checking internet connection..."
INTERNET_OK=0
if command -v curl >/dev/null 2>&1; then
  if curl -fsSLI --max-time 8 https://pypi.org/simple/ >/dev/null 2>&1 || \
     curl -fsSLI --max-time 8 https://www.python.org/ >/dev/null 2>&1; then
    INTERNET_OK=1
  fi
elif command -v wget >/dev/null 2>&1; then
  if wget -q --spider --timeout=8 https://pypi.org/simple/ || \
     wget -q --spider --timeout=8 https://www.python.org/; then
    INTERNET_OK=1
  fi
else
  INTERNET_OK=1
fi

if [ "$INTERNET_OK" -ne 1 ]; then
  echo "[ERROR] No active internet connection detected (cannot reach pypi.org or python.org)." | tee -a "$LOG_FILE"
  fail
fi
echo "[OK] Internet connection verified." | tee -a "$LOG_FILE"

# 2. Locate highest compatible Python 3.10+
find_python() {
  for cand in python3.15 python3.14 python3.13 python3.12 python3.11 python3.10 python3 python; do
    if command -v "$cand" >/dev/null 2>&1; then
      if "$cand" -c 'import sys; raise SystemExit(0 if sys.version_info[:2] >= (3,10) else 1)' >/dev/null 2>&1; then
        command -v "$cand"
        return 0
      fi
    fi
  done
  return 1
}

echo
echo "[2/7] Checking for latest Python (3.10+)..."
PYTHON_BIN="$(find_python || true)"

if [ -n "$PYTHON_BIN" ]; then
  PY_VER="$("$PYTHON_BIN" -c 'import sys; print(sys.version.split()[0])')"
  echo "[OK] Compatible Python $PY_VER found at $PYTHON_BIN (skipping Python install)." | tee -a "$LOG_FILE"
else
  echo "[INFO] No compatible Python (3.10 - 3.13) found. Attempting safe side-by-side install..." | tee -a "$LOG_FILE"
  OS_NAME="$(uname -s)"
  if [ "$OS_NAME" = "Darwin" ]; then
    if command -v brew >/dev/null 2>&1; then
      echo "[INFO] Installing latest Python via Homebrew..."
      brew install python >> "$LOG_FILE" 2>&1 || brew upgrade python >> "$LOG_FILE" 2>&1 || {
        echo "[ERROR] Homebrew failed to install latest Python. Install from https://www.python.org/downloads/macos/." | tee -a "$LOG_FILE"
        fail
      }
      PYTHON_BIN="$(find_python || true)"
    else
      echo "[ERROR] Homebrew is not installed. Please install Python 3.12 from https://www.python.org/downloads/macos/ or install Homebrew first." | tee -a "$LOG_FILE"
      fail
    fi
  elif [ "$OS_NAME" = "Linux" ]; then
    if command -v apt-get >/dev/null 2>&1; then
      echo "[INFO] Installing python3 and python3-venv via apt-get (may prompt for sudo password)..."
      sudo apt-get update >> "$LOG_FILE" 2>&1 && \
      sudo apt-get install -y python3 python3-venv python3-pip >> "$LOG_FILE" 2>&1 || {
        echo "[ERROR] apt-get failed to install Python. See install_log.txt." | tee -a "$LOG_FILE"
        fail
      }
    elif command -v dnf >/dev/null 2>&1; then
      sudo dnf install -y python3.13 python3.13-pip >> "$LOG_FILE" 2>&1 || sudo dnf install -y python3 python3-pip >> "$LOG_FILE" 2>&1 || fail
    elif command -v pacman >/dev/null 2>&1; then
      sudo pacman -Sy --noconfirm python python-pip >> "$LOG_FILE" 2>&1 || fail
    else
      echo "[ERROR] Could not detect a supported package manager (apt/dnf/pacman). Please install Python 3.12 manually." | tee -a "$LOG_FILE"
      fail
    fi
    PYTHON_BIN="$(find_python || true)"
  else
    echo "[ERROR] Unsupported operating system: $OS_NAME" | tee -a "$LOG_FILE"
    fail
  fi

  if [ -z "$PYTHON_BIN" ] || [ ! -x "$PYTHON_BIN" ]; then
    echo "[ERROR] Compatible Python (3.10 - 3.13) still not found after installation." | tee -a "$LOG_FILE"
    fail
  fi
  echo "[OK] Installed Python at $PYTHON_BIN" | tee -a "$LOG_FILE"
fi

# 3. Create virtual environment
echo
echo "[3/7] Preparing virtual environment (.venv)..."
if [ -x "$VENV_PY" ]; then
  if ! "$VENV_PY" -c 'import sys; raise SystemExit(0 if sys.version_info[:2] >= (3,10) else 1)' >/dev/null 2>&1; then
    echo "[INFO] Recreating incompatible virtual environment..."
    rm -rf "$VENV_DIR"
  fi
fi
if [ ! -x "$VENV_PY" ]; then
  "$PYTHON_BIN" -m venv "$VENV_DIR" >> "$LOG_FILE" 2>&1 || {
    echo "[ERROR] Failed to create virtual environment. On Debian/Ubuntu run: sudo apt install python3-venv" | tee -a "$LOG_FILE"
    fail
  }
fi
echo "[OK] Virtual environment ready."

# 4. Install dependencies
echo
echo "[4/7] Upgrading pip and installing requirements.txt..."
"$VENV_PY" -m pip install --upgrade pip setuptools wheel >> "$LOG_FILE" 2>&1 || true
"$VENV_PY" -m pip install --prefer-binary -r "$SCRIPT_DIR/requirements.txt" >> "$LOG_FILE" 2>&1 || {
  echo "[ERROR] Failed to install dependencies from requirements.txt. Check install_log.txt." | tee -a "$LOG_FILE"
  fail
}
echo "[OK] All Python libraries installed."

# 5. Environment & NLP resources
echo
echo "[5/7] Configuring .env and NLP resources..."
"$VENV_PY" "$SCRIPT_DIR/setup_check.py" --generate-env >> "$LOG_FILE" 2>&1 || fail
"$VENV_PY" "$SCRIPT_DIR/setup_check.py" --install-nlp >> "$LOG_FILE" 2>&1 || true
echo "[OK] Environment and NLP resources prepared."

# 6. Database initialization
echo
echo "[6/7] Initializing SQLite database and RSS feed registry..."
"$VENV_PY" "$SCRIPT_DIR/setup_check.py" --init-db >> "$LOG_FILE" 2>&1 || fail
echo "[OK] Database ready."

# 7. Verify installation
echo
echo "[7/7] Verifying complete installation..."
"$VENV_PY" "$SCRIPT_DIR/setup_check.py" --verify-all | tee -a "$LOG_FILE"
VERIFY_RC=${PIPESTATUS[0]}
if [ "$VERIFY_RC" -ne 0 ]; then
  fail
fi

date > "$MARKER_FILE"
echo
echo "============================================================================"
echo "  INSTALLATION COMPLETED SUCCESSFULLY!"
echo "============================================================================"
echo "  To start the website anytime:"
echo "      ./run.sh"
echo "  Website URL:     http://127.0.0.1:5000"
echo "  Admin Dashboard: http://127.0.0.1:5000/admin"
echo "  Install Log:     install_log.txt"
echo
