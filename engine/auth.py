"""Lightweight, secure SQLite authentication for TaxSaathi.

Uses only Python stdlib:
- Salted PBKDF2-HMAC-SHA256 password hashing (200,000 iterations)
- Constant-time comparison via hmac.compare_digest
- Cryptographic session tokens stored server-side with expiry
- Never stores PAN, Aadhaar, or bank details
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from pathlib import Path
from typing import Any

from .calculator import ValidationError

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "auth.db"
SESSION_COOKIE = "taxsaathi_session"
SESSION_TTL_SECONDS = 7 * 24 * 60 * 60  # 7 days (Keep me signed in)
SESSION_SHORT_TTL_SECONDS = 24 * 60 * 60  # 1 day (browser-session cookie)
PBKDF2_ITERATIONS = 200_000
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _connect() -> sqlite3.Connection:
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


def _create_session(conn: sqlite3.Connection, user_id: int, remember: bool = True) -> str:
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
    with contextlib.closing(_connect()) as conn:
        try:
            cur = conn.execute(
                "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                (clean_name, clean_email, pw_hash, now),
            )
            user_id = int(cur.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise ValidationError("An account with this email already exists. Please sign in.", field="email", code="email_exists") from exc
        token = _create_session(conn, user_id, remember=remember)

    return {"id": user_id, "name": clean_name, "email": clean_email}, token


def login_user(email: str, password: str, remember: bool = True) -> tuple[dict[str, Any], str]:
    clean_email = (email or "").strip().lower()
    raw_password = password or ""

    if not EMAIL_RE.match(clean_email) or not raw_password:
        raise ValidationError("Please enter both your email and password.", field="email")

    with contextlib.closing(_connect()) as conn:
        row = conn.execute(
            "SELECT id, name, email, password_hash FROM users WHERE email = ?",
            (clean_email,),
        ).fetchone()
        if not row or not _verify_password(raw_password, row["password_hash"]):
            raise ValidationError("Incorrect email or password.", field="password", code="invalid_credentials")
        token = _create_session(conn, int(row["id"]), remember=remember)

    return {"id": int(row["id"]), "name": row["name"], "email": row["email"]}, token


def get_user_by_token(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    now = int(time.time())
    with contextlib.closing(_connect()) as conn:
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
    with contextlib.closing(_connect()) as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()
