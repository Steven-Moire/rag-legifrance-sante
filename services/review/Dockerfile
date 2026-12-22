# review-app — build context is this directory:
#   docker build -f services/review/Dockerfile -t review-app services/review

# ── builder : installe uniquement les deps runtime ──────────────────────────
FROM python:3.12-slim AS builder
WORKDIR /build

RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --only-binary=":all:" pip==26.2.1 \
    && pip install --no-cache-dir --only-binary=":all:" --require-hashes -r requirements.txt

# ── runtime : image finale minimale ─────────────────────────────────────────
FROM python:3.12-slim

RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/home/app/service/src

RUN useradd --create-home --uid 1001 app

WORKDIR /home/app/service

COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin/uvicorn /usr/local/bin/uvicorn

# src/review_app/views/templates/ ships inside src/ — Jinja2Templates resolves
# "src/review_app/views/templates" relative to CWD, hence WORKDIR above.
COPY src/ ./src/
RUN chown -R app:app /home/app/service

USER app

ARG PORT=8100
ENV PORT=${PORT}
EXPOSE ${PORT}

HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://localhost:'+os.environ['PORT']+'/v1/health')" || exit 1

CMD ["sh", "-c", "uvicorn review_app.main:app --host 0.0.0.0 --port ${PORT} --workers 2"]
