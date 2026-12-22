# NOT BUILT OR TESTED YET (no Docker on the machine where this was written).
# The image holds the code only. The Chroma store and the embedding model live in a volume:
#   python -m rag.ingest            # on the host, builds data/chroma (about 30 min on CPU)
#   docker build -t rag-legifrance .
#   docker run -p 8000:8000 -v "$PWD/data:/app/data" rag-legifrance
# On first start the model (intfloat/multilingual-e5-large, about 2 GB) is downloaded into
# data/hf through HF_HOME and reused afterwards. Pass -e ANTHROPIC_API_KEY=... for generation.
# The process runs as an unprivileged user (uid 10001): the mounted data/ folder must be writable by it,
# e.g. `chown -R 10001 data` on the host, or run with `--user "$(id -u):$(id -g)"`.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt \
 && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
COPY rag ./rag
ENV RAG_DATA_DIR=/app/data \
    RAG_DB_DIR=/app/data/chroma \
    HF_HOME=/app/data/hf
USER 10001
EXPOSE 8000
CMD ["uvicorn", "rag.api:app", "--host", "0.0.0.0", "--port", "8000"]
