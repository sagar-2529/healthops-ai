import sqlite3
import tempfile
import unittest
from pathlib import Path

from app import sql


class SqlSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "claims.db"
        conn = sqlite3.connect(self.db_path)
        conn.execute("CREATE TABLE claims (claim_id TEXT, amount REAL, status TEXT)")
        conn.executemany(
            "INSERT INTO claims VALUES (?, ?, ?)",
            [("C1", 10, "Approved"), ("C2", 20, "Rejected")],
        )
        conn.commit()
        conn.close()
        self.original_path = sql.DB_PATH
        sql.DB_PATH = self.db_path

    def tearDown(self):
        sql.DB_PATH = self.original_path
        self.temp_dir.cleanup()

    def test_allows_read_query(self):
        self.assertEqual(sql.execute_readonly("SELECT count(*) AS total FROM claims"), [{"total": 2}])

    def test_allows_cte_read_query(self):
        self.assertTrue(sql.is_safe_select("WITH c AS (SELECT * FROM claims) SELECT * FROM c"))

    def test_normalizes_status_comparisons(self):
        query = sql.normalize_status_comparisons(
            "SELECT count(*) FROM claims WHERE status = 'rejected'"
        )
        self.assertIn("LOWER(status) = 'rejected'", query)
        self.assertEqual(sql.execute_readonly(query), [{"count(*)": 1}])

    def test_rejects_write_and_unapproved_function(self):
        self.assertFalse(sql.is_safe_select("SELECT * FROM claims; DROP TABLE claims"))
        with self.assertRaises(ValueError):
            sql.execute_readonly("SELECT load_extension('anything')")
        with self.assertRaises(ValueError):
            sql.execute_readonly("SELECT name FROM sqlite_master")

    def test_limits_large_results(self):
        conn = sqlite3.connect(self.db_path)
        conn.executemany(
            "INSERT INTO claims VALUES (?, ?, ?)",
            [(str(i), i, "Approved") for i in range(600)],
        )
        conn.commit()
        conn.close()
        with self.assertRaises(ValueError):
            sql.execute_readonly("SELECT * FROM claims")
