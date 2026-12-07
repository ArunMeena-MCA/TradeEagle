# Task runner (https://github.com/casey/just). Windows users can run the same commands directly.

# install Python (uv) and JS (npm) dependencies
setup:
    uv sync --all-packages
    npm install

# API on :8000 with SQLite + in-process pipeline + offline mock LLM
api:
    uv run uvicorn te_api.main:app --reload --port 8000

web-bank:
    npm run dev:bank

# whole stack in Docker (Postgres, Redis, MinIO, Keycloak, ClamAV, API, worker, web)
up:
    docker compose -f infra/compose/docker-compose.yml up --build

test:
    uv run pytest

lint:
    uv run ruff check packages apps/api apps/worker
    npm run lint

seed:
    uv run python scripts/seed_demo.py

schemas:
    uv run python scripts/export_schemas.py

migrate:
    cd apps/api && uv run alembic upgrade head
