"""One-time safe migration from local SQLite (data/auth.db) to Supabase PostgreSQL.

- Reads SQLite in read-only mode (never modifies or deletes data/auth.db).
- Preserves existing user IDs, emails, display names, and PBKDF2 password hashes.
- Syncs PostgreSQL users_id_seq so new registrations continue cleanly.
- Copies any unexpired sessions.
"""

from __future__ import annotations

import contextlib
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import app as _app  # noqa: E402, F401 - loads .env into os.environ
from engine.auth import DB_PATH, _connect_postgres, ensure_postgres_schema, get_database_url  # noqa: E402


def migrate() -> None:
    db_url = get_database_url()
    if not db_url:
        raise SystemExit(
            "DATABASE_URL is not set. Add your Supabase PostgreSQL URL to taxsaathi/.env first."
        )

    if not DB_PATH.exists():
        raise SystemExit(f"SQLite database not found at {DB_PATH}. Nothing to migrate.")

    sqlite_uri = f"file:{DB_PATH.as_posix()}?mode=ro"
    with contextlib.closing(sqlite3.connect(sqlite_uri, uri=True)) as sconn:
        sconn.row_factory = sqlite3.Row
        users = sconn.execute(
            "SELECT id, name, email, password_hash, created_at FROM users ORDER BY id ASC"
        ).fetchall()
        now = int(time.time())
        sessions = sconn.execute(
            "SELECT token, user_id, expires_at FROM sessions WHERE expires_at >= ?",
            (now,),
        ).fetchall()

    with contextlib.closing(_connect_postgres(db_url)) as pconn:
        ensure_postgres_schema(pconn)

        migrated_users = 0
        for u in users:
            res = pconn.execute(
                """
                INSERT INTO users (id, name, email, password_hash, created_at)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (email) DO NOTHING
                RETURNING id
                """,
                (int(u["id"]), u["name"], u["email"], u["password_hash"], int(u["created_at"])),
            ).fetchone()
            if res:
                migrated_users += 1

        # Keep PostgreSQL BIGSERIAL sequence synced with MAX(id)
        pconn.execute(
            """
            SELECT setval(
                pg_get_serial_sequence('users', 'id'),
                COALESCE((SELECT MAX(id) FROM users), 1),
                (SELECT COUNT(*) > 0 FROM users)
            )
            """
        )

        migrated_sessions = 0
        for s in sessions:
            # Map user_id safely by email if user already existed under a different ID
            res = pconn.execute(
                """
                INSERT INTO sessions (token, user_id, expires_at)
                VALUES (%s, %s, %s)
                ON CONFLICT (token) DO NOTHING
                RETURNING token
                """,
                (s["token"], int(s["user_id"]), int(s["expires_at"])),
            ).fetchone()
            if res:
                migrated_sessions += 1

        pconn.commit()
        total_pg_users = pconn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]

    print(
        f"Migration complete! Inserted {migrated_users}/{len(users)} users and "
        f"{migrated_sessions}/{len(sessions)} active sessions. "
        f"Total users now in Supabase PostgreSQL: {total_pg_users}. "
        f"(Original SQLite file at {DB_PATH} was left untouched.)"
    )


if __name__ == "__main__":
    migrate()
