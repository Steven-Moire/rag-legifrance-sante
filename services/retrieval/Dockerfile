# ── builder : installe uniquement les deps runtime ──────────────────────────
FROM python:3.12-slim AS builder
WORKDIR /build

RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*

# requirements.txt seul — pas de dev tools dans l'image.
# Les groupes [inference] (sentence-transformers/torch) et [clustering]
# (umap-learn/scikit-learn — requis par /v1/clusters/build) sont installés
# séparément, hors lockfile hashé : voir doc/note du service si tu veux les
# figer aussi dans requirements.txt plutôt que les tirer à part.
#
# torch CPU-only installé EN PREMIER depuis l'index dédié PyTorch : le service
# tourne exclusivement CPU (device="cpu" dans encode_service.py, aucun GPU
# requis — cf. .env.example, gpu.enabled=false par défaut dans values-k8s.yaml),
# mais le wheel par défaut sur PyPI embarque le runtime CUDA complet (~2 Go).
# En le satisfaisant d'abord avec la variante CPU (~200 Mo), l'install de
# sentence-transformers juste après ne retélécharge pas la version CUDA.
COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=":all:" pip==26.2.1 \
    && pip install --no-cache-dir --only-binary=":all:" --require-hashes -r requirements.txt \
    && pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.9.1 \
    && pip install --no-cache-dir "sentence-transformers>=3.0.0" "umap-learn>=0.5.6" "scikit-learn>=1.5.0"

# ── runtime : image finale minimale ─────────────────────────────────────────
FROM python:3.12-slim

RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1

# Utilisateur non-root
RUN useradd --create-home --uid 1001 app

WORKDIR /home/app/service

COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin/uvicorn /usr/local/bin/uvicorn

COPY src/ ./src/
RUN mkdir -p data/raw data/sandbox && chown -R app:app /home/app/service

USER app

ARG PORT=8000
ENV PORT=${PORT}
EXPOSE ${PORT}

HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:${PORT}/v1/health')" || exit 1

CMD ["sh", "-c", "uvicorn src.main:app --host 0.0.0.0 --port ${PORT} --workers 1"]
