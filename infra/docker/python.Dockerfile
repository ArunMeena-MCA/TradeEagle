# Shared image for the API and the worker (CPU only). Build from repo root:
#   docker build -f infra/docker/python.Dockerfile -t tradeeagle-py .
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN useradd --create-home --uid 10001 app
WORKDIR /app

COPY packages/ packages/
COPY apps/api/ apps/api/
COPY apps/worker/ apps/worker/
COPY prompts/ prompts/
COPY samples/ samples/
RUN pip install --upgrade pip && \
    for p in packages/py-core packages/py-domain packages/py-swift packages/py-rules packages/py-screening \
             packages/py-ai packages/py-engine apps/api apps/worker; do pip install "./$p" || exit 1; done

ENV PROMPTS_DIR=/app/prompts
USER app
EXPOSE 8000
CMD ["uvicorn", "te_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
