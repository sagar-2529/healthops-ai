import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from app import audit, auth


class AuthAndAuditTests(unittest.TestCase):
    def setUp(self):
        self.original_auth_enabled = auth.AUTH_ENABLED
        self.original_users = auth.AUTH_USERS_JSON
        auth.AUTH_ENABLED = True
        auth.AUTH_USERS_JSON = json.dumps({
            "analyst": {"api_key": "analyst-key", "role": "analyst"},
            "approver": {"api_key": "approver-key", "role": "approver"},
        })
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_audit_path = audit.AUDIT_DB_PATH
        audit.AUDIT_DB_PATH = Path(self.temp_dir.name) / "audit.db"

    def tearDown(self):
        auth.AUTH_ENABLED = self.original_auth_enabled
        auth.AUTH_USERS_JSON = self.original_users
        audit.AUDIT_DB_PATH = self.original_audit_path
        self.temp_dir.cleanup()

    def test_authenticates_configured_key_and_rejects_unknown_key(self):
        principal = auth.principal_from_api_key("analyst-key")
        self.assertEqual((principal.username, principal.role), ("analyst", "analyst"))
        self.assertIsNone(auth.principal_from_api_key("wrong-key"))

    def test_audit_records_event_payload(self):
        audit.record_event("analyst", "sql_prepared", sql_query="SELECT count(*) FROM claims")
        conn = sqlite3.connect(audit.AUDIT_DB_PATH)
        try:
            row = conn.execute("SELECT actor, event_type, payload FROM audit_events").fetchone()
        finally:
            conn.close()
        self.assertEqual(row[0:2], ("analyst", "sql_prepared"))
        self.assertIn("SELECT count", row[2])
