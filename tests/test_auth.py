"""Unit & validation tests for TaxSaathi authentication module."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import engine.auth as auth
from engine.calculator import ValidationError


class TestAuth(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_db = auth.DB_PATH
        auth.DB_PATH = Path(self._tmp.name) / "auth_test.db"

    def tearDown(self):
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


if __name__ == "__main__":
    unittest.main()
