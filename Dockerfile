FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    TOKENIZERS_PARALLELISM=false

COPY requirements.txt requirements-cpu.txt ./
# The project uses embeddings, not GPU inference. Install CPU-only PyTorch so
# the image does not pull multi-gigabyte NVIDIA/CUDA runtime libraries.
RUN pip install --no-cache-dir -r requirements-cpu.txt \
    && pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY data ./data
COPY scripts ./scripts
COPY README.md .

# Generated SQLite and Chroma files are intentionally excluded from source control.
# Build reproducible demo data and the RAG index from the tracked PDFs instead.
RUN python -m scripts.create_sample_data && python -m scripts.ingest_documents

EXPOSE 8000 8501
