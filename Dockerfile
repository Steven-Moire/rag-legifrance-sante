# NOT BUILT OR TESTED YET (no Docker on the machine where this was written).
# The image holds the code only. The Chroma store and the embedding model live in a volume:
#   python -m rag.ingest            # on the host, builds data/chroma (about 30 min on CPU)
#   docker build -t rag-legifrance .
#   docker run -p 8000:8000 -v "$PWD/data:/app/data" rag-legifrance
# On first start the model (intfloat/multilingual-e5-large, about 2 GB) is downloaded into
# data/hf through HF_HOME and reused afterwards. Pass -e ANTHROPIC_API_KEY=... for generation.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt
COPY rag ./rag
ENV RAG_DATA_DIR=/app/data \
    RAG_DB_DIR=/app/data/chroma \
    HF_HOME=/app/data/hf
EXPOSE 8000
CMD ["uvicorn", "rag.api:app", "--host", "0.0.0.0", "--port", "8000"]
