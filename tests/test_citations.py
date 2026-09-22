import unittest

from app.citations import format_pdf_citation


class CitationTests(unittest.TestCase):
    def test_formats_precise_pdf_page_and_chunk(self):
        self.assertEqual(
            format_pdf_citation({"source": "policy.pdf", "page": 2, "chunk_index": 4}),
            "policy.pdf (page 3), chunk 5",
        )
