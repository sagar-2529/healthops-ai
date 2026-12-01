import unittest
from unittest.mock import patch

from app.rag import normalize_company_id, retrieve


class FakeStore:
    def __init__(self):
        self.query = None
        self.kwargs = None

    def similarity_search_with_relevance_scores(self, query, **kwargs):
        self.query = query
        self.kwargs = kwargs
        return [("selected-company-document", 0.9)]


class CompanyScopingTests(unittest.TestCase):
    def test_normalizes_company_name_into_stable_workspace_id(self):
        self.assertEqual(normalize_company_id(" Acme Health & Co. "), "acme-health-co")

    def test_retrieval_filters_by_company_and_selected_documents(self):
        store = FakeStore()
        with patch("app.rag.build_vectorstore", return_value=store):
            results = retrieve(
                "What does the policy say?",
                company_id="acme-health",
                document_ids=["acme-health/claims-policy.pdf"],
            )

        self.assertEqual(results, [("selected-company-document", 0.9)])
        self.assertEqual(
            store.kwargs["filter"],
            {
                "$and": [
                    {"company_id": "acme-health"},
                    {"document_id": {"$in": ["acme-health/claims-policy.pdf"]}},
                ]
            },
        )

    def test_retrieval_skips_search_when_no_documents_are_selected(self):
        with patch("app.rag.build_vectorstore") as store:
            self.assertEqual(retrieve("Question", company_id="acme-health", document_ids=[]), [])
        store.assert_not_called()
