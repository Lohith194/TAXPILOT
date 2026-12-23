"""Secure authentication for TAXPILOT supporting Supabase PostgreSQL and local SQLite.

- Uses Supabase PostgreSQL via `DATABASE_URL` (psycopg) when configured.
- Falls back to local SQLite (`data/auth.db`) when `DATABASE_URL` is unset.
- Salted PBKDF2-HMAC-SHA256 password hashing (200,000 iterations) — portable
  across SQLite and PostgreSQL without re-hashing existing accounts.
- Constant-time comparison via hmac.compare_digest.
- Cryptographic session tokens stored server-side with expiry.
- Never stores PAN, Aadhaar, or bank details.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from .calculator import ValidationError

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:  # pragma: no cover - optional until psycopg is installed
    psycopg = None  # type: ignore[assignment]
    dict_row = None  # type: ignore[assignment]

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "auth.db"
SESSION_COOKIE = "taxsaathi_session"
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60  # 7 days (Keep me signed in)
SESSION_SHORT_TTL_SECONDS = 24 * 60 * 60  # 1 day (browser-session cookie)
PBKDF2_ITERATIONS = 200_000
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_PG_INITIALIZED_URLS: set[str] = set()


def get_database_url() -> str:
    """Return normalized PostgreSQL DATABASE_URL if configured, else empty string."""
    raw = os.environ.get("DATABASE_URL", "").strip()
    if not raw:
        return ""
    if raw.startswith("postgres://"):
        raw = "postgresql://" + raw[len("postgres://"):]
    parsed = urlparse(raw)
    query = dict(parse_qsl(parsed.query, keep_blank_values=True))
    if "sslmode" not in query and parsed.hostname not in ("localhost", "127.0.0.1", None):
        query["sslmode"] = "require"
    return urlunparse(parsed._replace(query=urlencode(query)))


def get_auth_backend_name() -> str:
    """Return active authentication database backend name without exposing secrets."""
    return "postgresql" if get_database_url() else "sqlite"


def _resolve_db_url() -> str:
    """Return PostgreSQL URL if configured; forbid silent SQLite fallback on Render."""
    db_url = get_database_url()
    if not db_url and os.environ.get("RENDER", "").strip().lower() in {"1", "true", "yes"}:
        raise RuntimeError(
            "DATABASE_URL is not set on Render. Refusing to fall back to ephemeral SQLite."
        )
    return db_url


def _connect_sqlite() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at INTEGER NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )
    conn.commit()
    return conn


def ensure_postgres_schema(conn: Any) -> None:
    """Create users and sessions tables in Supabase PostgreSQL if missing."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id BIGSERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at BIGINT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            expires_at BIGINT NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions (expires_at)")
    conn.commit()


def _connect_postgres(db_url: str) -> Any:
    if psycopg is None:
        raise RuntimeError(
            "psycopg is required for PostgreSQL. Run: pip install psycopg[binary]"
        )
    conn = psycopg.connect(db_url, row_factory=dict_row)
    if db_url not in _PG_INITIALIZED_URLS:
        ensure_postgres_schema(conn)
        _PG_INITIALIZED_URLS.add(db_url)
    return conn


def _hash_password(password: str, salt: bytes | None = None) -> str:
    salt_bytes = salt or secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_bytes, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt_bytes.hex()}${derived.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        algo, iter_str, salt_hex, hash_hex = stored.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt_bytes = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except (ValueError, TypeError):
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_bytes, iterations)
    return hmac.compare_digest(actual, expected)


def _create_session_sqlite(conn: sqlite3.Connection, user_id: int, remember: bool = True) -> str:
    now = int(time.time())
    conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
    token = secrets.token_urlsafe(32)
    ttl = SESSION_TTL_SECONDS if remember else SESSION_SHORT_TTL_SECONDS
    conn.execute(
        "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
        (token, user_id, now + ttl),
    )
    conn.commit()
    return token


def _create_session_pg(conn: Any, user_id: int, remember: bool = True) -> str:
    now = int(time.time())
    conn.execute("DELETE FROM sessions WHERE expires_at < %s", (now,))
    token = secrets.token_urlsafe(32)
    ttl = SESSION_TTL_SECONDS if remember else SESSION_SHORT_TTL_SECONDS
    conn.execute(
        "INSERT INTO sessions (token, user_id, expires_at) VALUES (%s, %s, %s)",
        (token, user_id, now + ttl),
    )
    conn.commit()
    return token


def register_user(name: str, email: str, password: str, remember: bool = True) -> tuple[dict[str, Any], str]:
    clean_name = (name or "").strip()
    clean_email = (email or "").strip().lower()
    raw_password = password or ""

    if len(clean_name) < 2:
        raise ValidationError("Please enter your name (at least 2 characters).", field="name")
    if len(clean_name) > 80:
        raise ValidationError("Name must be 80 characters or fewer.", field="name")
    if not EMAIL_RE.match(clean_email):
        raise ValidationError("Please enter a valid email address.", field="email")
    if len(raw_password) < 6:
        raise ValidationError("Password must be at least 6 characters.", field="password")

    pw_hash = _hash_password(raw_password)
    now = int(time.time())
    db_url = _resolve_db_url()

    if db_url:
        with contextlib.closing(_connect_postgres(db_url)) as conn:
            try:
                row = conn.execute(
                    "INSERT INTO users (name, email, password_hash, created_at) VALUES (%s, %s, %s, %s) RETURNING id",
                    (clean_name, clean_email, pw_hash, now),
                ).fetchone()
                user_id = int(row["id"])
            except Exception as exc:
                if psycopg is not None and isinstance(exc, psycopg.errors.UniqueViolation):
                    conn.rollback()
                    raise ValidationError(
                        "An account with this email already exists. Please sign in.",
                        field="email",
                        code="email_exists",
                    ) from exc
                raise
            token = _create_session_pg(conn, user_id, remember=remember)
        return {"id": user_id, "name": clean_name, "email": clean_email}, token

    with contextlib.closing(_connect_sqlite()) as conn:
        try:
            cur = conn.execute(
                "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (clean_name, clean_email, pw_hash, now),
            )
            user_id = int(cur.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise ValidationError(
                "An account with this email already exists. Please sign in.",
                field="email",
                code="email_exists",
            ) from exc
        token = _create_session_sqlite(conn, user_id, remember=remember)

    return {"id": user_id, "name": clean_name, "email": clean_email}, token


def login_user(email: str, password: str, remember: bool = True) -> tuple[dict[str, Any], str]:
    clean_email = (email or "").strip().lower()
    raw_password = password or ""

    if not EMAIL_RE.match(clean_email) or not raw_password:
        raise ValidationError("Please enter both your email and password.", field="email")

    db_url = _resolve_db_url()
    if db_url:
        with contextlib.closing(_connect_postgres(db_url)) as conn:
            row = conn.execute(
                "SELECT id, name, email, password_hash FROM users WHERE email = %s",
                (clean_email,),
            ).fetchone()
            if not row or not _verify_password(raw_password, row["password_hash"]):
                raise ValidationError("Incorrect email or password.", field="password", code="invalid_credentials")
            token = _create_session_pg(conn, int(row["id"]), remember=remember)
        return {"id": int(row["id"]), "name": row["name"], "email": row["email"]}, token

    with contextlib.closing(_connect_sqlite()) as conn:
        row = conn.execute(
            "SELECT id, name, email, password_hash FROM users WHERE email = ?",
            (clean_email,),
        ).fetchone()
        if not row or not _verify_password(raw_password, row["password_hash"]):
            raise ValidationError("Incorrect email or password.", field="password", code="invalid_credentials")
        token = _create_session_sqlite(conn, int(row["id"]), remember=remember)

    return {"id": int(row["id"]), "name": row["name"], "email": row["email"]}, token


def get_user_by_token(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    now = int(time.time())
    db_url = _resolve_db_url()

    if db_url:
        with contextlib.closing(_connect_postgres(db_url)) as conn:
            row = conn.execute(
                """
                SELECT u.id, u.name, u.email
                FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token = %s AND s.expires_at >= %s
                """,
                (token, now),
            ).fetchone()
            if not row:
                return None
        return {"id": int(row["id"]), "name": row["name"], "email": row["email"]}

    with contextlib.closing(_connect_sqlite()) as conn:
        row = conn.execute(
            """
            SELECT u.id, u.name, u.email
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ? AND s.expires_at >= ?
            """,
            (token, now),
        ).fetchone()
        if not row:
            return None
    return {"id": int(row["id"]), "name": row["name"], "email": row["email"]}


def delete_session(token: str | None) -> None:
    if not token:
        return
    db_url = _resolve_db_url()

    if db_url:
        with contextlib.closing(_connect_postgres(db_url)) as conn:
            conn.execute("DELETE FROM sessions WHERE token = %s", (token,))
            conn.commit()
        return

    with contextlib.closing(_connect_sqlite()) as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
