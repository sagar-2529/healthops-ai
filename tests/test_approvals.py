import unittest
from unittest.mock import patch

from app import approvals


class ApprovalTests(unittest.TestCase):
    def test_approval_is_single_use(self):
        approval_id = approvals.create_approval("How many claims?", "SELECT count(*) FROM claims")
        approved = approvals.consume_approval(approval_id)
        self.assertIsNotNone(approved)
        self.assertEqual(approved.sql_query, "SELECT count(*) FROM claims")
        self.assertIsNone(approvals.consume_approval(approval_id))
