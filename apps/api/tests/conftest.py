import os
import tempfile
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp(prefix="te-test-"))
# Optional real-Postgres run (exercises RLS): TEST_DATABASE_URL = app role (non-superuser),
# TEST_ADMIN_DATABASE_URL = owner used to reset the schema with Alembic between tests.
PG_URL = os.environ.get("TEST_DATABASE_URL")
os.environ.update({
    "ENV": "test", "AUTH_MODE": "dev", "LLM_PROVIDER_DEFAULT": "mock", "PIPELINE_MODE": "inline",
    "DATABASE_URL": PG_URL or f"sqlite+aiosqlite:///{(_tmp / 'test.db').as_posix()}",
    "STORAGE_LOCAL_ROOT": str(_tmp / "objects"), "OCR_PROVIDER": "native",
})

import httpx  # noqa: E402
from te_api.main import create_app, create_schema_if_needed  # noqa: E402

SAMPLES = Path(__file__).resolve().parents[3] / "samples"


@pytest.fixture
async def client():
    from te_core.config import get_settings
    from te_core.db import dispose_engine

    get_settings.cache_clear()
    await dispose_engine()
    if PG_URL:
        import subprocess
        import sys

        env = {**os.environ, "DATABASE_URL": os.environ["TEST_ADMIN_DATABASE_URL"]}
        api_dir = Path(__file__).resolve().parents[1]
        for cmd in (["downgrade", "base"], ["upgrade", "head"]):
            subprocess.run([sys.executable, "-m", "alembic", *cmd], cwd=api_dir, env=env, check=True,
                           capture_output=True)
    else:
        db = _tmp / "test.db"
        if db.exists():
            db.unlink()
        await create_schema_if_needed()
    app = create_app()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c
    await dispose_engine()


@pytest.fixture
def samples_dir():
    return SAMPLES


async def login(client, email, roles, tenant="demo-bank", org=None):
    r = await client.post("/api/v1/auth/dev-token", json={"email": email, "roles": roles, "tenant_slug": tenant,
                                                          "org_slug": org})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
