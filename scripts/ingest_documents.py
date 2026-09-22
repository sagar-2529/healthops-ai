from app.rag import ingest_documents

count = ingest_documents()
print(f"Ingested {count} chunks.")
