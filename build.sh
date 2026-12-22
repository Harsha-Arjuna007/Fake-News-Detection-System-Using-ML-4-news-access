#!/usr/bin/env bash
set -euo pipefail

echo "[BUILD] Upgrading pip and installing Python dependencies..."
pip install --upgrade pip
pip install --prefer-binary -r requirements.txt

echo "[BUILD] Downloading optional NLTK NLP resources (graceful fallback if unavailable)..."
python setup_check.py --install-nlp || true

echo "[BUILD] Initializing database schema and RSS feed registry..."
python setup_check.py --init-db

echo "[BUILD] Build completed successfully."
