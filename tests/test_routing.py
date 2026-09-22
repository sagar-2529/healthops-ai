import unittest

from app.routing import fallback_route


class RoutingTests(unittest.TestCase):
    def test_routes_analytics_to_data(self):
        self.assertEqual(fallback_route("What percentage of claims were rejected?")[0], "data")

    def test_routes_policy_to_document(self):
        self.assertEqual(fallback_route("What does the policy say about resubmission?")[0], "document")

    def test_routes_concepts_to_general(self):
        self.assertEqual(fallback_route("What is a vector database?")[0], "general")
