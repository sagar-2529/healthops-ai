from pathlib import Path
from functools import lru_cache
from hashlib import sha256
from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import DOCS_DIR, VECTOR_DIR, EMBEDDING_MODEL, RAG_RELEVANCE_THRESHOLD
from app.retrieval import keep_relevant

COLLECTION = "healthops_docs"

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

def ingest_documents() -> int:
    pdfs = list(Path(DOCS_DIR).glob("*.pdf"))
    if not pdfs:
        raise FileNotFoundError(
            f"No PDFs found in {DOCS_DIR}. Add public documents first."
        )

    documents_by_source = {}
    for pdf in pdfs:
        loader = PyPDFLoader(str(pdf))
        docs = loader.load()
        for doc in docs:
            doc.metadata["source"] = pdf.name
        documents_by_source[pdf.name] = docs

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=900,
        chunk_overlap=150,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    store = build_vectorstore()
    total_chunks = 0
    for source, documents in documents_by_source.items():
        chunks = splitter.split_documents(documents)
        for chunk_index, chunk in enumerate(chunks):
            chunk.metadata["chunk_index"] = chunk_index
            chunk.metadata["document_id"] = source
        # Replace a source as a unit so changed PDFs cannot leave stale chunks behind.
        store.delete(where={"source": source})
        ids = [
            f"{source}::{sha256(d.page_content.encode()).hexdigest()[:16]}::{i}"
            for i, d in enumerate(chunks)
        ]
        store.add_documents(chunks, ids=ids)
        total_chunks += len(chunks)
    return total_chunks

def retrieve(query: str, k: int = 4) -> list[tuple[object, float]]:
    """Return only sufficiently relevant chunks, retaining their similarity score."""
    store = build_vectorstore()
    matches = store.similarity_search_with_relevance_scores(query, k=k)
    return keep_relevant(matches, RAG_RELEVANCE_THRESHOLD)
