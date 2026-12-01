from pathlib import Path
from functools import lru_cache
from hashlib import sha256
import re
from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import DOCS_DIR, VECTOR_DIR, EMBEDDING_MODEL, RAG_RELEVANCE_THRESHOLD
from app.retrieval import keep_relevant

COLLECTION = "healthops_docs"


def normalize_company_id(company_name: str) -> str:
    """Create a stable, safe workspace identifier from an admin-provided name."""
    normalized = re.sub(r"[^a-z0-9]+", "-", company_name.strip().lower()).strip("-")
    if not normalized:
        raise ValueError("Enter a company workspace name using letters or numbers.")
    return normalized[:80]

@lru_cache(maxsize=1)
def get_embeddings():
    return HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL)

@lru_cache(maxsize=1)
def build_vectorstore():
    return Chroma(
        collection_name=COLLECTION,
        persist_directory=str(VECTOR_DIR),
        embedding_function=get_embeddings(),
    )


def _company_id_for_path(pdf: Path) -> str:
    """Keep root-level demo files in a separate shared workspace."""
    return "shared" if pdf.parent == DOCS_DIR else pdf.parent.name


def document_catalog() -> list[dict[str, str | float]]:
    """List PDFs available for selection in the company-scoped RAG workspace."""
    catalog: list[dict[str, str | float]] = []
    for pdf in sorted(DOCS_DIR.rglob("*.pdf")):
        company_id = _company_id_for_path(pdf)
        catalog.append(
            {
                "company_id": company_id,
                "document_id": f"{company_id}/{pdf.name}",
                "source": pdf.name,
                "size_kb": round(pdf.stat().st_size / 1024, 1),
            }
        )
    return catalog


def ingest_documents() -> int:
    pdfs = list(Path(DOCS_DIR).rglob("*.pdf"))
    if not pdfs:
        raise FileNotFoundError(
            f"No PDFs found in {DOCS_DIR}. Add public documents first."
        )

    documents_by_source = {}
    for pdf in pdfs:
        company_id = _company_id_for_path(pdf)
        document_id = f"{company_id}/{pdf.name}"
        loader = PyPDFLoader(str(pdf))
        docs = loader.load()
        for doc in docs:
            doc.metadata["source"] = pdf.name
            doc.metadata["company_id"] = company_id
            doc.metadata["document_id"] = document_id
        documents_by_source[document_id] = docs

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=900,
        chunk_overlap=150,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    store = build_vectorstore()
    # Remove chunks written by pre-workspace versions of the application.
    # New chunks always carry a company_id and can therefore be safely filtered.
    existing = store.get(include=["metadatas"])
    legacy_ids = [
        chunk_id
        for chunk_id, metadata in zip(existing.get("ids", []), existing.get("metadatas", []))
        if not metadata or "company_id" not in metadata
    ]
    if legacy_ids:
        store.delete(ids=legacy_ids)

    total_chunks = 0
    for document_id, documents in documents_by_source.items():
        chunks = splitter.split_documents(documents)
        for chunk_index, chunk in enumerate(chunks):
            chunk.metadata["chunk_index"] = chunk_index
            chunk.metadata["document_id"] = document_id
        # Replace a source as a unit so changed PDFs cannot leave stale chunks behind.
        store.delete(where={"document_id": document_id})
        ids = [
            f"{document_id}::{sha256(d.page_content.encode()).hexdigest()[:16]}::{i}"
            for i, d in enumerate(chunks)
        ]
        store.add_documents(chunks, ids=ids)
        total_chunks += len(chunks)
    return total_chunks

def retrieve(
    query: str,
    k: int = 4,
    company_id: str | None = None,
    document_ids: list[str] | None = None,
) -> list[tuple[object, float]]:
    """Return relevant chunks, optionally limited to an active company and PDFs."""
    if document_ids == []:
        return []
    store = build_vectorstore()
    filters: dict | None = None
    if company_id and document_ids:
        filters = {
            "$and": [
                {"company_id": company_id},
                {"document_id": {"$in": sorted(set(document_ids))}},
            ]
        }
    elif company_id:
        filters = {"company_id": company_id}
    elif document_ids:
        filters = {"document_id": {"$in": sorted(set(document_ids))}}
    matches = store.similarity_search_with_relevance_scores(query, k=k, filter=filters)
    return keep_relevant(matches, RAG_RELEVANCE_THRESHOLD)
