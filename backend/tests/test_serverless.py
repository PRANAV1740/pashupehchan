"""Serverless (Vercel) hosting: entry point, engine options and safe defaults."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
from sqlalchemy.pool import NullPool

from app.config import Settings
from app.db import engine, engine_options, init_db
from app.migrate import head_revision, is_at_head

BACKEND = Path(__file__).resolve().parent.parent


def test_vercel_entry_exports_the_fastapi_app():
    spec = importlib.util.spec_from_file_location("vercel_entry", BACKEND / "api" / "index.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    from app.main import app

    assert module.app is app


def test_vercel_config_routes_everything_to_the_function():
    cfg = json.loads((BACKEND / "vercel.json").read_text(encoding="utf-8"))
    assert cfg["rewrites"] == [{"source": "/(.*)", "destination": "/api/index"}]
    assert "api/index.py" in cfg["functions"]


def test_vercel_env_var_switches_on_serverless_mode(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    assert Settings().serverless is True
    monkeypatch.setenv("PASHU_SERVERLESS", "false")  # explicit override wins
    assert Settings().serverless is False
    monkeypatch.delenv("PASHU_SERVERLESS")
    monkeypatch.delenv("VERCEL")
    assert Settings().serverless is False


def test_serverless_never_writes_images_to_disk():
    assert Settings(store_images=True, serverless=False).images_on_disk is True
    assert Settings(store_images=True, serverless=True).images_on_disk is False


def test_serverless_postgres_uses_no_local_pool_and_no_prepared_statements():
    opts = engine_options("postgresql+psycopg://u:p@db-pooler.example/neondb", serverless=True)
    assert opts["poolclass"] is NullPool
    assert opts["connect_args"] == {"prepare_threshold": None}
    # A normal server keeps its pool.
    assert "poolclass" not in engine_options("postgresql+psycopg://u:p@db/x", serverless=False)


def test_serverless_refuses_sqlite():
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        engine_options("sqlite:///pashupehchan.db", serverless=True)


def test_init_db_is_a_cheap_no_op_at_head():
    init_db()  # schema already at head from the session fixture
    assert is_at_head(engine)
    assert head_revision()


def test_neon_style_urls_are_normalised(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@ep-x-pooler.neon.tech/neondb?sslmode=require")
    assert Settings().effective_database_url == "postgresql+psycopg://u:p@ep-x-pooler.neon.tech/neondb?sslmode=require"
