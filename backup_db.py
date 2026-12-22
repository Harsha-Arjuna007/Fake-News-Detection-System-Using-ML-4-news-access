"""Database backup utility for SQLite (local) and PostgreSQL (online via DATABASE_URL).

Creates timestamped backups inside ./backups/ and keeps the most recent N backups.
Never exports admin password hashes in JSON snapshots.

Usage:
    python backup_db.py
    python backup_db.py --keep 14
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from config import Config
from database import Database


def create_backup(output_dir: Path = Config.BASE_DIR / "backups", keep: int = 14) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    db = Database(Config.DB_PATH, database_url=Config.DATABASE_URL)

    # 1. Safe JSON snapshot (works for both PostgreSQL and SQLite; excludes password hashes)
    json_path = output_dir / f"portal_backup_{stamp}.json"
    snapshot = db.export_backup_data()
    json_path.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[OK] JSON backup saved: {json_path} (backend: {db.backend_name})")

    # 2. Online binary SQLite backup when running locally on SQLite
    if not db.is_postgres and Config.DB_PATH.exists():
        sqlite_backup = output_dir / f"portal_sqlite_{stamp}.db"
        src = sqlite3.connect(str(Config.DB_PATH))
        dst = sqlite3.connect(str(sqlite_backup))
        try:
            src.backup(dst)
            print(f"[OK] SQLite binary backup saved: {sqlite_backup}")
        finally:
            dst.close()
            src.close()
    elif db.is_postgres:
        print("[INFO] For full PostgreSQL binary dumps, run: pg_dump \"$DATABASE_URL\" > backup.sql")

    # 3. Rotate older backup files
    for pattern in ("portal_backup_*.json", "portal_sqlite_*.db"):
        files = sorted(output_dir.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
        for old in files[keep:]:
            old.unlink(missing_ok=True)
            print(f"[CLEAN] Removed old backup: {old.name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Back up The Bharat database.")
    parser.add_argument("--keep", type=int, default=14, help="Number of recent backups to retain.")
    args = parser.parse_args()
    create_backup(keep=max(1, args.keep))


if __name__ == "__main__":
    main()
