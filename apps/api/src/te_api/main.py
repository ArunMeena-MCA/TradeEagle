"""FastAPI application factory. Run: ``uvicorn te_api.main:app --reload``."""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from te_core.config import get_settings
from te_core.db import dispose_engine, get_engine
from te_core.errors import AppError
from te_core.logging import configure_logging, get_logger

from te_api.routers import ai_usage, auth, verification

log = get_logger(__name__)


async def create_schema_if_needed() -> None:
    """Dev/test convenience for SQLite. Postgres environments use Alembic migrations (apps/api/migrations)."""
    from te_core.models import Base

    engine = get_engine()
    if engine.dialect.name == "sqlite":
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            await conn.run_sync(_add_missing_sqlite_columns)


def _add_missing_sqlite_columns(conn) -> None:  # type: ignore[no-untyped-def]
    """Dev SQLite only: create_all never alters existing tables, so add nullable columns added since then."""
    from sqlalchemy import inspect, text
    from sqlalchemy.schema import CreateColumn
    from te_core.models import Base

    insp = inspect(conn)
    for table in Base.metadata.sorted_tables:
        if not insp.has_table(table.name):
            continue
        have = {c["name"] for c in insp.get_columns(table.name)}
        for col in table.columns:
            if col.name not in have and col.nullable:
                ddl = str(CreateColumn(col).compile(dialect=conn.dialect))
                conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {ddl}"))


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging(get_settings().log_level)
    await create_schema_if_needed()
    resume = None
    if get_settings().pipeline_mode == "inline" and get_settings().env != "test":
        # documents left 'processing' by a previous process (e.g. --reload restart) are picked up again
        import asyncio

        from te_engine.verification import resume_interrupted

        resume = asyncio.create_task(resume_interrupted())
    yield
    if resume is not None and not resume.done():
        resume.cancel()
    await dispose_engine()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="TradeEagle API", version="0.1.0", lifespan=lifespan,
                  docs_url="/docs" if s.is_dev else None, openapi_url="/openapi.json" if s.is_dev else None)
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])

    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # type: ignore[no-untyped-def]
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        return resp

    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code,
                            content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}})

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"error": {"code": "validation_failed",
                                                                "message": "invalid request",
                                                                "details": exc.errors()}})

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error")
        return JSONResponse(status_code=500, content={"error": {"code": "internal_error",
                                                                "message": "internal server error"}})

    # /health for probes; /api/v1/health for the web client, which prefixes every call with /api/v1
    @app.get("/health")
    @app.get("/api/v1/health", include_in_schema=False)
    async def health() -> dict[str, str]:
        return {"status": "ok", "region": s.region, "llm_provider": s.llm_provider_default}

    for r in (auth.router, verification.router, ai_usage.router):
        app.include_router(r, prefix="/api/v1")
    return app


app = create_app()
