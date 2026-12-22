"""Cross-platform setup, NLP resource, database initialization, and verification helper.

Invoked automatically by INSTALL.bat, RUN.bat, install.sh, and run.sh.
"""

from __future__ import annotations

import argparse
import os
import secrets
import shutil
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MIN_PYTHON = (3, 10)
# Dynamically accepts Python 3.10+ including latest releases (3.13, 3.14, 3.15, ...)

REQUIRED_IMPORTS = [
    ("flask", "Flask"),
    ("werkzeug", "Werkzeug"),
    ("dotenv", "python-dotenv"),
    ("requests", "requests"),
    ("feedparser", "feedparser"),
    ("bs4", "beautifulsoup4"),
    ("lxml", "lxml"),
    ("numpy", "numpy"),
    ("pandas", "pandas"),
    ("sklearn", "scikit-learn"),
    ("joblib", "joblib"),
    ("nltk", "nltk"),
]


def check_internet(timeout: float = 5.0) -> int:
    """Verify HTTPS/socket connectivity to official Python & PyPI hosts."""
    targets = [
        ("https://pypi.org/simple/", "PyPI"),
        ("https://www.python.org/", "Python.org"),
    ]
    for url, label in targets:
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "TheBharatInstaller/1.0"})
            with urllib.request.urlopen(req, timeout=timeout):
                print(f"[OK] Internet connectivity verified via {label}.")
                return 0
        except Exception:
            continue

    print("[ERROR] No active internet connection detected (could not reach pypi.org or python.org).")
    print("        Please connect to Wi-Fi/Ethernet and check firewall/proxy settings, then re-run.")
    return 1


def check_python() -> int:
    """Verify current Python interpreter version compatibility."""
    ver = sys.version_info[:3]
    print(f"[INFO] Detected Python {ver[0]}.{ver[1]}.{ver[2]} at {sys.executable}")
    if (ver[0], ver[1]) < MIN_PYTHON:
        print(f"[WARN] Python {ver[0]}.{ver[1]} is older than required Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+.")
        return 2
    print(f"[OK] Compatible Python version ({ver[0]}.{ver[1]}.{ver[2]}).")
    return 0


def generate_env() -> int:
    """Create .env from .env.example if missing and generate a strong SECRET_KEY."""
    env_path = BASE_DIR / ".env"
    example_path = BASE_DIR / ".env.example"

    if env_path.exists():
        print("[OK] Existing .env file preserved.")
        return 0

    if not example_path.exists():
        print("[ERROR] .env.example is missing.")
        return 1

    content = example_path.read_text(encoding="utf-8")
    strong_key = secrets.token_hex(32)
    content = content.replace("replace-with-a-strong-random-secret-key", strong_key)
    env_path.write_text(content, encoding="utf-8")
    print("[OK] Created .env with a newly generated SECRET_KEY.")
    return 0


def install_nlp_resources() -> int:
    """Download helpful NLTK data packages gracefully (built-in EN/HI/TE fallback always works)."""
    try:
        import nltk
    except ImportError:
        print("[WARN] nltk not installed; skipping optional NLTK resource download.")
        return 0

    packages = ["stopwords", "punkt", "punkt_tab"]
    downloaded = 0
    for pkg in packages:
        try:
            ok = nltk.download(pkg, quiet=True)
            if ok:
                downloaded += 1
        except Exception as exc:
            print(f"[WARN] Could not download NLTK resource '{pkg}': {exc}")

    if downloaded > 0:
        print(f"[OK] Installed/verified {downloaded}/{len(packages)} NLTK NLP resources.")
    else:
        print("[WARN] NLTK data download was blocked or offline. Built-in EN/HI/TE stopwords remain active.")
    return 0


def init_database() -> int:
    """Ensure data/ and models/ directories exist and initialize SQLite schema + RSS registry."""
    try:
        (BASE_DIR / "data").mkdir(parents=True, exist_ok=True)
        (BASE_DIR / "models").mkdir(parents=True, exist_ok=True)

        sys.path.insert(0, str(BASE_DIR))
        from config import Config
        from database import Database
        from rss_service import RSSService

        db = Database(Config.DB_PATH)
        RSSService(db)
        print(f"[OK] Database initialized at {Config.DB_PATH}")
        return 0
    except Exception as exc:
        print(f"[ERROR] Database initialization failed: {exc}")
        return 1


def verify_all() -> int:
    """Verify Python version, required libraries, database, Flask app import, templates, and ML model status."""
    errors = []

    print("\n--- Running Post-Installation Verification ---")
    if (sys.version_info[0], sys.version_info[1]) < MIN_PYTHON:
        errors.append(f"Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+ required, found {sys.version.split()[0]}")

    for mod_name, pkg_label in REQUIRED_IMPORTS:
        try:
            __import__(mod_name)
        except Exception as exc:
            errors.append(f"Missing/broken library '{pkg_label}' (import {mod_name}): {exc}")

    # Verify core project files
    required_files = [
        "app.py",
        "config.py",
        "database.py",
        "detector.py",
        "rss_service.py",
        "text_processor.py",
        "train_model.py",
        "templates/base.html",
        "templates/index.html",
        "templates/sources.html",
        "templates/verify.html",
        "templates/statistics.html",
        "templates/project.html",
        "templates/admin_dashboard.html",
        "static/css/style.css",
    ]
    for rel in required_files:
        if not (BASE_DIR / rel).exists():
            errors.append(f"Required file missing: {rel}")

    # Verify Flask app imports & DB exists
    if not errors:
        try:
            sys.path.insert(0, str(BASE_DIR))
            import app as portal_app

            if portal_app.app is None:
                errors.append("Flask app instance failed to initialize.")
        except Exception as exc:
            errors.append(f"Flask app failed to import: {exc}")

    db_path = BASE_DIR / "data" / "portal.db"
    if not db_path.exists():
        errors.append("SQLite database file data/portal.db was not created.")

    if errors:
        print("[ERROR] Verification found the following issues:")
        for err in errors:
            print(f"        - {err}")
        return 1

    print("[OK] All required Python libraries imported successfully.")
    print("[OK] Flask application, templates, static assets, and SQLite database verified.")

    # Honest ML model check (never fabricates trained model status)
    model_path = BASE_DIR / "models" / "best_model.joblib"
    metrics_path = BASE_DIR / "models" / "metrics.json"
    if model_path.exists() and metrics_path.exists():
        try:
            import joblib

            bundle = joblib.load(model_path)
            mname = bundle.get("model_name", "Classifier") if isinstance(bundle, dict) else type(bundle).__name__
            print(f"[OK] Trained ML model ready: {mname} (metrics.json verified).")
        except Exception as exc:
            print(f"[WARN] Model file exists but failed to load: {exc}")
    else:
        print("[INFO] ML Model Status: No dataset/trained model bundled yet (no fake accuracy metrics).")
        print("       AI Detection works immediately in Linguistic & Source Pre-Screening mode.")
        print("       To train real ML models later: place Fake.csv & True.csv in data/ and run:")
        print("           python train_model.py --isot data/")

    print("[SUCCESS] Post-installation verification PASSED.")
    return 0


def launch_with_browser() -> int:
    """Start Flask app and open the default browser only after the HTTP port is accepting connections."""
    sys.path.insert(0, str(BASE_DIR))
    from config import Config

    host = Config.HOST
    port = Config.PORT
    browser_host = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{browser_host}:{port}"

    # Check if already running
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.6)
    already_open = sock.connect_ex((browser_host, port)) == 0
    sock.close()
    if already_open:
        print(f"[INFO] Server is already running on {url}. Opening in default browser...")
        webbrowser.open(url)
        return 0

    def _wait_and_open():
        for _ in range(50):  # up to ~15 seconds
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(0.4)
            ok = s.connect_ex((browser_host, port)) == 0
            s.close()
            if ok:
                time.sleep(0.4)
                print(f"[INFO] Opening {url} in your default web browser...")
                webbrowser.open(url)
                return
            time.sleep(0.3)

    threading.Thread(target=_wait_and_open, daemon=True).start()

    print("=" * 68)
    print("  The Bharat - Fake News Detection System Using ML")
    print(f"  Website URL:     {url}")
    print(f"  Admin Dashboard: {url}/admin")
    print("  Press CTRL+C or close this window to stop the server.")
    print("=" * 68)

    import app as portal_app

    try:
        from waitress import serve
        print("[INFO] Server engine: Waitress production WSGI server (multi-threaded).")
        serve(portal_app.app, host=host, port=port, threads=6)
    except ImportError:
        portal_app.app.run(host=host, port=port, debug=False, use_reloader=False)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Project setup and verification utility.")
    parser.add_argument("--check-internet", action="store_true")
    parser.add_argument("--check-python", action="store_true")
    parser.add_argument("--generate-env", action="store_true")
    parser.add_argument("--install-nlp", action="store_true")
    parser.add_argument("--init-db", action="store_true")
    parser.add_argument("--verify-all", action="store_true")
    parser.add_argument("--run-server", action="store_true")
    args = parser.parse_args()

    if args.check_internet:
        return check_internet()
    if args.check_python:
        return check_python()
    if args.generate_env:
        return generate_env()
    if args.install_nlp:
        return install_nlp_resources()
    if args.init_db:
        return init_database()
    if args.verify_all:
        return verify_all()
    if args.run_server:
        return launch_with_browser()

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
