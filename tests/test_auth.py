"""Unit & validation tests for TAXPILOT authentication module (SQLite + PostgreSQL)."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import engine.auth as auth
from engine.calculator import ValidationError


class TestAuthSQLite(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_db = auth.DB_PATH
        auth.DB_PATH = Path(self._tmp.name) / "auth_test.db"
        self._env_patch = patch.dict(os.environ, {"DATABASE_URL": ""})
        self._env_patch.start()

    def tearDown(self):
        self._env_patch.stop()
        auth.DB_PATH = self._orig_db
        self._tmp.cleanup()

    def test_register_and_session_lookup(self):
        user, token = auth.register_user("Rahul Sharma", "Rahul@Example.com", "strongpass123")
        self.assertEqual(user["email"], "rahul@example.com")
        self.assertEqual(user["name"], "Rahul Sharma")
        found = auth.get_user_by_token(token)
        self.assertIsNotNone(found)
        self.assertEqual(found["id"], user["id"])

    def test_duplicate_email_rejected(self):
        auth.register_user("Rahul", "dup@example.com", "secret123")
        with self.assertRaises(ValidationError) as ctx:
            auth.register_user("Other", "DUP@example.com", "secret456")
        self.assertEqual(ctx.exception.code, "email_exists")

    def test_validation_errors(self):
        with self.assertRaises(ValidationError):
            auth.register_user("A", "valid@example.com", "secret123")
        with self.assertRaises(ValidationError):
            auth.register_user("Valid Name", "not-an-email", "secret123")
        with self.assertRaises(ValidationError):
            auth.register_user("Valid Name", "valid@example.com", "123")

    def test_login_success_and_wrong_password(self):
        user, _ = auth.register_user("Priya", "priya@example.com", "mypassword")
        logged_in, tok = auth.login_user("priya@example.com", "mypassword", remember=False)
        self.assertEqual(logged_in["id"], user["id"])
        self.assertIsNotNone(auth.get_user_by_token(tok))

        with self.assertRaises(ValidationError) as ctx:
            auth.login_user("priya@example.com", "wrongpassword")
        self.assertEqual(ctx.exception.code, "invalid_credentials")

    def test_logout_invalidates_session(self):
        _, token = auth.register_user("Suresh", "suresh@example.com", "secure999")
        self.assertIsNotNone(auth.get_user_by_token(token))
        auth.delete_session(token)
        self.assertIsNone(auth.get_user_by_token(token))


class TestAuthPostgres(unittest.TestCase):
    def test_database_url_normalizes_and_adds_sslmode(self):
        with patch.dict(
            os.environ,
            {"DATABASE_URL": "postgres://user:pass@aws-0-ap-south-1.pooler.supabase.com:6543/postgres"},
        ):
            normalized = auth.get_database_url()
        self.assertTrue(normalized.startswith("postgresql://"))
        self.assertIn("sslmode=require", normalized)

    def test_postgres_register_login_lookup_and_logout(self):
        fake_conn = MagicMock()
        stored_hash = auth._hash_password("secret123")

        def execute_side_effect(sql, params=None):
            cursor = MagicMock()
            if "INSERT INTO users" in sql:
                cursor.fetchone.return_value = {"id": 42}
            elif "SELECT id, name, email, password_hash FROM users" in sql:
                cursor.fetchone.return_value = {
                    "id": 42,
                    "name": "Ananya",
                    "email": "ananya@example.com",
                    "password_hash": stored_hash,
                }
            elif "FROM sessions s" in sql:
                cursor.fetchone.return_value = {
                    "id": 42,
                    "name": "Ananya",
                    "email": "ananya@example.com",
                }
            return cursor

        fake_conn.execute.side_effect = execute_side_effect
        fake_psycopg = MagicMock()
        fake_psycopg.connect.return_value = fake_conn

        url = "postgresql://postgres.ref:pw@aws-0-ap-south-1.pooler.supabase.com:6543/postgres?sslmode=require"
        auth._PG_INITIALIZED_URLS.discard(url)
        with patch.object(auth, "psycopg", fake_psycopg), patch.dict(os.environ, {"DATABASE_URL": url}):
            user, tok = auth.register_user("Ananya", "ananya@example.com", "secret123")
            self.assertEqual(user["id"], 42)
            self.assertTrue(len(tok) > 10)

            logged_in, tok2 = auth.login_user("ananya@example.com", "secret123")
            self.assertEqual(logged_in["email"], "ananya@example.com")
            self.assertTrue(len(tok2) > 10)

            found = auth.get_user_by_token(tok2)
            self.assertEqual(found["name"], "Ananya")

            auth.delete_session(tok2)
            self.assertTrue(any("DELETE FROM sessions WHERE token = %s" in str(c.args[0]) for c in fake_conn.execute.call_args_list))


if __name__ == "__main__":
    unittest.main()
