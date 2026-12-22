"""Dual-engine persistence layer: PostgreSQL (online via DATABASE_URL) or SQLite (local).

Supports:
- Zero-setup SQLite at data/portal.db when DATABASE_URL is not set (local Windows/macOS/Linux).
- Persistent PostgreSQL automatically when DATABASE_URL is set (Render, Railway, Supabase, Neon, VPS).
- Safe JSON backup export (never includes admin password hashes).
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from werkzeug.security import check_password_hash, generate_password_hash

from config import Config

try:
    import psycopg2
    import psycopg2.extras
    HAS_PSYCOPG2 = True
except ImportError:
    psycopg2 = None
    HAS_PSYCOPG2 = False


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _normalize_pg_url(url: str) -> str:
    """Convert legacy postgres:// scheme (used by some hosts) to postgresql://."""
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url


class _DBCursorWrapper:
    """Minimal adapter exposing fetchone/fetchall/lastrowid/rowcount across SQLite & psycopg2."""

    def __init__(self, cursor, is_postgres: bool):
        self._cur = cursor
        self._is_pg = is_postgres

    @property
    def rowcount(self) -> int:
        return self._cur.rowcount

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()


class _DBConnWrapper:
    """Context-managed DB connection wrapper normalizing placeholder syntax (`?` -> `%s`)."""

    def __init__(self, raw_conn, is_postgres: bool):
        self._conn = raw_conn
        self.is_postgres = is_postgres

    def __enter__(self) -> "_DBConnWrapper":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        try:
            if exc_type is not None:
                self._conn.rollback()
        finally:
            self._conn.close()

    def _sql(self, query: str) -> str:
        return query.replace("?", "%s") if self.is_postgres else query

    def execute(self, query: str, params: tuple | list = ()) -> _DBCursorWrapper:
        sql = self._sql(query)
        if self.is_postgres:
            cur = self._conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
            cur.execute(sql, tuple(params))
        else:
            cur = self._conn.execute(sql, tuple(params))
        return _DBCursorWrapper(cur, self.is_postgres)

    def executemany(self, query: str, seq_of_params: list) -> None:
        sql = self._sql(query)
        if self.is_postgres:
            with self._conn.cursor() as cur:
                cur.executemany(sql, seq_of_params)
        else:
            self._conn.executemany(sql, seq_of_params)

    def commit(self) -> None:
        self._conn.commit()


class Database:
    """Thread-safe PostgreSQL/SQLite wrapper using per-operation connections."""

    def __init__(self, db_path: Path = Config.DB_PATH, database_url: Optional[str] = None):
        env_url = database_url if database_url is not None else os.environ.get("DATABASE_URL", "").strip()
        self.database_url = _normalize_pg_url(env_url) if env_url else ""
        self.is_postgres = bool(self.database_url)
        self.backend_name = "PostgreSQL" if self.is_postgres else "SQLite"
        self.db_path = Path(db_path)

        if self.is_postgres:
            if not HAS_PSYCOPG2:
                raise RuntimeError(
                    "DATABASE_URL is configured for PostgreSQL, but 'psycopg2-binary' is not installed. "
                    "Run: pip install psycopg2-binary"
                )
        else:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self.init_schema()

    def _connect(self) -> _DBConnWrapper:
        if self.is_postgres:
            raw = psycopg2.connect(self.database_url, connect_timeout=10)
            return _DBConnWrapper(raw, True)
        raw = sqlite3.connect(str(self.db_path), timeout=10)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA journal_mode=WAL;")
        raw.execute("PRAGMA foreign_keys=ON;")
        return _DBConnWrapper(raw, False)

    def ping(self) -> bool:
        """Lightweight database connectivity check for /healthz."""
        try:
            with self._connect() as conn:
                conn.execute("SELECT 1").fetchone()
            return True
        except Exception:
            return False

    def init_schema(self) -> None:
        id_col = "SERIAL PRIMARY KEY" if self.is_postgres else "INTEGER PRIMARY KEY AUTOINCREMENT"
        statements = [
            f"""
            CREATE TABLE IF NOT EXISTS admin_users (
                id {id_col},
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                is_default_password INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                last_login TEXT
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS verification_logs (
                id {id_col},
                input_type TEXT NOT NULL,
                title TEXT,
                source_url TEXT,
                language TEXT NOT NULL,
                verdict TEXT NOT NULL,
                confidence REAL NOT NULL,
                real_probability REAL NOT NULL,
                analysis_mode TEXT NOT NULL,
                word_count INTEGER DEFAULT 0,
                suspicious_count INTEGER DEFAULT 0,
                summary TEXT,
                created_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS feed_status (
                feed_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                language TEXT NOT NULL,
                category TEXT NOT NULL,
                url TEXT NOT NULL,
                status TEXT NOT NULL,
                article_count INTEGER DEFAULT 0,
                latency_ms INTEGER DEFAULT 0,
                error_message TEXT,
                enabled INTEGER NOT NULL DEFAULT 1,
                last_checked TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS cached_articles (
                id TEXT PRIMARY KEY,
                feed_id TEXT NOT NULL,
                source_name TEXT NOT NULL,
                source_domain TEXT,
                language TEXT NOT NULL,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                summary TEXT,
                link TEXT NOT NULL,
                image_url TEXT,
                published_at TEXT,
                published_ts INTEGER DEFAULT 0,
                fetched_at TEXT NOT NULL
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_articles_lang_cat ON cached_articles (language, category, published_ts DESC)",
            "CREATE INDEX IF NOT EXISTS idx_logs_created ON verification_logs (created_at DESC)",
        ]

        with self._connect() as conn:
            for stmt in statements:
                conn.execute(stmt)

            row = conn.execute("SELECT COUNT(*) AS cnt FROM admin_users").fetchone()
            count = row["cnt"] if isinstance(row, dict) else row[0]
            env_user = Config.DEFAULT_ADMIN_USERNAME.strip()
            env_pass = Config.DEFAULT_ADMIN_PASSWORD
            is_env_default = (env_pass == "BharatAdmin@2026")

            if count == 0:
                conn.execute(
                    """
                    INSERT INTO admin_users (username, password_hash, is_default_password, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        env_user,
                        generate_password_hash(env_pass),
                        1 if is_env_default else 0,
                        _utc_now(),
                    ),
                )
            elif env_user and env_pass:
                # Sync .env credentials when replacing the initial default bootstrap account
                # or when a new ADMIN_USERNAME is configured in .env after first startup.
                existing_env = conn.execute(
                    "SELECT * FROM admin_users WHERE username = ?", (env_user,)
                ).fetchone()
                if existing_env:
                    if existing_env["is_default_password"] and not check_password_hash(existing_env["password_hash"], env_pass):
                        conn.execute(
                            "UPDATE admin_users SET password_hash = ?, is_default_password = ? WHERE id = ?",
                            (generate_password_hash(env_pass), 1 if is_env_default else 0, existing_env["id"]),
                        )
                elif not is_env_default or env_user != "admin":
                    bootstrap_row = conn.execute(
                        "SELECT * FROM admin_users WHERE is_default_password = 1 ORDER BY id ASC LIMIT 1"
                    ).fetchone()
                    if bootstrap_row:
                        conn.execute(
                            """
                            UPDATE admin_users
                            SET username = ?, password_hash = ?, is_default_password = ?
                            WHERE id = ?
                            """,
                            (env_user, generate_password_hash(env_pass), 1 if is_env_default else 0, bootstrap_row["id"]),
                        )
                    else:
                        conn.execute(
                            """
                            INSERT INTO admin_users (username, password_hash, is_default_password, created_at)
                            VALUES (?, ?, ?, ?)
                            """,
                            (env_user, generate_password_hash(env_pass), 1 if is_env_default else 0, _utc_now()),
                        )
            conn.commit()

    # ---------------- Admin Auth ----------------

    def authenticate_admin(self, username: str, password: str) -> Optional[Dict]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM admin_users WHERE username = ?", (username.strip(),)
            ).fetchone()
            if not row or not check_password_hash(row["password_hash"], password):
                return None
            now = _utc_now()
            conn.execute("UPDATE admin_users SET last_login = ? WHERE id = ?", (now, row["id"]))
            conn.commit()
            return {
                "id": row["id"],
                "username": row["username"],
                "is_default_password": bool(row["is_default_password"]),
                "last_login": now,
            }

    def update_admin_password(self, username: str, current_password: str, new_password: str) -> Tuple[bool, str]:
        if len(new_password) < 8:
            return False, "New password must be at least 8 characters long."
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM admin_users WHERE username = ?", (username,)).fetchone()
            if not row or not check_password_hash(row["password_hash"], current_password):
                return False, "Current password is incorrect."
            conn.execute(
                "UPDATE admin_users SET password_hash = ?, is_default_password = 0 WHERE id = ?",
                (generate_password_hash(new_password), row["id"]),
            )
            conn.commit()
            return True, "Admin password updated successfully."

    def is_using_default_password(self, username: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT is_default_password FROM admin_users WHERE username = ?", (username,)
            ).fetchone()
            return bool(row and row["is_default_password"])

    # ---------------- Verification Logs ----------------

    def log_verification(self, input_type: str, result: Dict) -> int:
        params = (
            input_type,
            (result.get("title") or "")[:240],
            (result.get("source_url") or "")[:500],
            result.get("language", "en"),
            result.get("verdict", "UNVERIFIED"),
            float(result.get("confidence", 0.0)),
            float(result.get("real_probability", 0.0)),
            (result.get("analysis_mode") or "")[:180],
            int(result.get("word_count", 0)),
            len(result.get("suspicious_claims", [])),
            (result.get("summary") or "")[:500],
            _utc_now(),
        )
        with self._connect() as conn:
            if self.is_postgres:
                row = conn.execute(
                    """
                    INSERT INTO verification_logs
                    (input_type, title, source_url, language, verdict, confidence, real_probability,
                     analysis_mode, word_count, suspicious_count, summary, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    RETURNING id
                    """,
                    params,
                ).fetchone()
                conn.commit()
                return int(row["id"])
            else:
                cur = conn.execute(
                    """
                    INSERT INTO verification_logs
                    (input_type, title, source_url, language, verdict, confidence, real_probability,
                     analysis_mode, word_count, suspicious_count, summary, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    params,
                )
                conn.commit()
                return int(cur._cur.lastrowid)

    def get_verification_logs(self, limit: int = 100, verdict: str = "", query: str = "") -> List[Dict]:
        clauses = []
        params: list = []
        like_op = "ILIKE" if self.is_postgres else "LIKE"
        if verdict in ("REAL", "FAKE"):
            clauses.append("verdict = ?")
            params.append(verdict)
        if query:
            clauses.append(f"(title {like_op} ? OR summary {like_op} ? OR source_url {like_op} ?)")
            like = f"%{query}%"
            params.extend([like, like, like])

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM verification_logs {where} ORDER BY id DESC LIMIT ?"
        params.append(int(limit))

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def delete_verification_log(self, log_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM verification_logs WHERE id = ?", (int(log_id),))
            conn.commit()
            return cur.rowcount > 0

    def clear_verification_logs(self) -> int:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM verification_logs")
            conn.commit()
            return max(0, int(cur.rowcount))

    def get_verification_stats(self) -> Dict:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) AS cnt FROM verification_logs").fetchone()["cnt"]
            real_count = conn.execute(
                "SELECT COUNT(*) AS cnt FROM verification_logs WHERE verdict = 'REAL'"
            ).fetchone()["cnt"]
            fake_count = conn.execute(
                "SELECT COUNT(*) AS cnt FROM verification_logs WHERE verdict = 'FAKE'"
            ).fetchone()["cnt"]
            url_checks = conn.execute(
                "SELECT COUNT(*) AS cnt FROM verification_logs WHERE input_type = 'url'"
            ).fetchone()["cnt"]
            by_lang = conn.execute(
                "SELECT language, COUNT(*) AS cnt FROM verification_logs GROUP BY language"
            ).fetchall()
            return {
                "total": int(total),
                "real": int(real_count),
                "fake": int(fake_count),
                "url_checks": int(url_checks),
                "text_checks": int(total - url_checks),
                "by_language": {r["language"]: int(r["cnt"]) for r in by_lang},
            }

    # ---------------- Feed Status & Cached Articles ----------------

    def upsert_feed_status(self, entry: Dict) -> None:
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT enabled FROM feed_status WHERE feed_id = ?", (entry["feed_id"],)
            ).fetchone()
            enabled = existing["enabled"] if existing is not None else 1
            conn.execute(
                """
                INSERT INTO feed_status
                (feed_id, name, language, category, url, status, article_count, latency_ms, error_message, enabled, last_checked)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(feed_id) DO UPDATE SET
                    name = excluded.name,
                    language = excluded.language,
                    category = excluded.category,
                    url = excluded.url,
                    status = excluded.status,
                    article_count = excluded.article_count,
                    latency_ms = excluded.latency_ms,
                    error_message = excluded.error_message,
                    last_checked = excluded.last_checked
                """,
                (
                    entry["feed_id"],
                    entry["name"],
                    entry["language"],
                    entry["category"],
                    entry["url"],
                    entry["status"],
                    int(entry.get("article_count", 0)),
                    int(entry.get("latency_ms", 0)),
                    entry.get("error_message", ""),
                    enabled,
                    entry.get("last_checked") or _utc_now(),
                ),
            )
            conn.commit()

    def set_feed_enabled(self, feed_id: str, enabled: bool) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE feed_status SET enabled = ? WHERE feed_id = ?",
                (1 if enabled else 0, feed_id),
            )
            conn.commit()
            return cur.rowcount > 0

    def get_disabled_feed_ids(self) -> set:
        with self._connect() as conn:
            rows = conn.execute("SELECT feed_id FROM feed_status WHERE enabled = 0").fetchall()
            return {r["feed_id"] for r in rows}

    def get_all_feed_statuses(self) -> List[Dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM feed_status ORDER BY language ASC, category ASC, name ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def replace_feed_articles(self, feed_id: str, articles: List[Dict]) -> None:
        now = _utc_now()
        with self._connect() as conn:
            conn.execute("DELETE FROM cached_articles WHERE feed_id = ?", (feed_id,))
            if articles:
                conn.executemany(
                    """
                    INSERT INTO cached_articles
                    (id, feed_id, source_name, source_domain, language, category, title, summary,
                     link, image_url, published_at, published_ts, fetched_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (id) DO UPDATE SET
                        title = excluded.title,
                        summary = excluded.summary,
                        image_url = excluded.image_url,
                        published_at = excluded.published_at,
                        published_ts = excluded.published_ts,
                        fetched_at = excluded.fetched_at
                    """,
                    [
                        (
                            a["id"],
                            feed_id,
                            a["source_name"],
                            a.get("source_domain", ""),
                            a["language"],
                            a["category"],
                            a["title"],
                            a.get("summary", ""),
                            a["link"],
                            a.get("image_url", ""),
                            a.get("published_at", ""),
                            int(a.get("published_ts", 0)),
                            now,
                        )
                        for a in articles
                    ],
                )
            conn.commit()

    def get_articles(
        self,
        language: str = "en",
        category: str = "",
        limit: int = 30,
        query: str = "",
    ) -> List[Dict]:
        clauses = ["language = ?"]
        params: list = [language]
        like_op = "ILIKE" if self.is_postgres else "LIKE"
        if category and category not in ("latest", "trending", "all"):
            clauses.append("category = ?")
            params.append(category)
        if query:
            clauses.append(f"(title {like_op} ? OR summary {like_op} ? OR source_name {like_op} ?)")
            like = f"%{query}%"
            params.extend([like, like, like])

        clauses.append("feed_id NOT IN (SELECT feed_id FROM feed_status WHERE enabled = 0)")
        where = "WHERE " + " AND ".join(clauses)
        sql = f"SELECT * FROM cached_articles {where} ORDER BY published_ts DESC, fetched_at DESC LIMIT ?"
        params.append(int(limit))

        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def get_article_by_id(self, article_id: str) -> Optional[Dict]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cached_articles WHERE id = ?", (article_id,)
            ).fetchone()
            return dict(row) if row else None

    def get_cached_article_count(self) -> int:
        with self._connect() as conn:
            return int(conn.execute("SELECT COUNT(*) AS cnt FROM cached_articles").fetchone()["cnt"])

    def prune_feeds_not_in(self, allowed_feed_ids: set) -> None:
        """Remove any old feed statuses & cached articles outside the authorized 4-source list."""
        if not allowed_feed_ids:
            return
        placeholders = ",".join("?" for _ in allowed_feed_ids)
        params = tuple(allowed_feed_ids)
        with self._connect() as conn:
            conn.execute(f"DELETE FROM cached_articles WHERE feed_id NOT IN ({placeholders})", params)
            conn.execute(f"DELETE FROM feed_status WHERE feed_id NOT IN ({placeholders})", params)
            conn.commit()

    def get_all_cached_articles_for_matching(self, limit: int = 800) -> List[Dict]:
        """Return recent cached articles across ALL 3 languages (EN/HI/TE) for 4-source verification."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, feed_id, source_name, source_domain, language, title, summary, link
                FROM cached_articles
                WHERE feed_id NOT IN (SELECT feed_id FROM feed_status WHERE enabled = 0)
                ORDER BY published_ts DESC, fetched_at DESC
                LIMIT ?
                """,
                (int(limit),),
            ).fetchall()
            return [dict(r) for r in rows]

    # ---------------- Safe Backup Export ----------------

    def export_backup_data(self) -> Dict:
        """Return a safe JSON-serializable backup snapshot (never includes password hashes)."""
        return {
            "exported_at": _utc_now(),
            "database_backend": self.backend_name,
            "stats": self.get_verification_stats(),
            "verification_logs": self.get_verification_logs(limit=10000),
            "feed_status": self.get_all_feed_statuses(),
            "cached_article_count": self.get_cached_article_count(),
        }
