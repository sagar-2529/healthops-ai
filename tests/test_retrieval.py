import unittest

from app.retrieval import keep_relevant


class RetrievalQualityTests(unittest.TestCase):
    def test_discards_low_relevance_matches_and_preserves_scores(self):
        matches = [("strong", 0.8), ("weak", 0.2), ("boundary", 0.35)]
        self.assertEqual(keep_relevant(matches, 0.35), [("strong", 0.8), ("boundary", 0.35)])
