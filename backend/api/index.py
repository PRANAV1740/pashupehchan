"""Vercel entry point.

Vercel runs every ``*.py`` file under ``api/`` as a Python function and serves the
ASGI application exported as ``app``. ``vercel.json`` rewrites every path to this one
function, so FastAPI's own routing (``/health``, ``/auth/...``, ...) works unchanged.
Set the Vercel project's Root Directory to ``backend``.
"""
from __future__ import annotations

import sys
from pathlib import Path

# Make the ``app`` package importable however the runtime sets the working directory.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app  # noqa: E402,F401
