"""Shared pytest fixtures.

The app's settings and engine are module-level singletons, so the throwaway
database is configured here, before anything from ``app`` is imported. Every test
gets an empty database (rows are wiped after each test) migrated to head.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="pashu_test_"))
os.environ.pop("DATABASE_URL", None)  # never let a real database URL leak into tests
for _var in ("VERCEL", "PASHU_SERVERLESS"):  # tests run as a normal (non-serverless) host
    os.environ.pop(_var, None)
# CI also runs the suite against a disposable Postgres via PASHU_TEST_DATABASE_URL.
os.environ["PASHU_DATABASE_URL"] = os.environ.get("PASHU_TEST_DATABASE_URL") or f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["PASHU_MEDIA_DIR"] = str(_TMP / "media")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def tmp_root() -> Path:
    return _TMP


@pytest.fixture(scope="session", autouse=True)
def _schema() -> None:
    init_db()


@pytest.fixture(autouse=True)
def _clean_db():
    yield
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())


@pytest.fixture
def client():
    """Anonymous client (no Authorization header)."""
    with TestClient(app) as c:
        yield c


@pytest.fixture
def farmer(client):
    from helpers import register

    return register(app, client, name="Farmer A")


@pytest.fixture
def make_farmer(client):
    from helpers import register

    def _make(name: str = "Farmer", **kw):
        return register(app, client, name=name, **kw)

    return _make


@pytest.fixture
def the_app():
    return app
