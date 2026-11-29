"""End-to-end HTTP test of the path the PWA uses.

Since WS1 every route requires sign-in, so this script now runs the maintained
pytest version (tests/test_api_e2e.py), which signs in as a test farmer against a
throwaway database.

Run:  .venv\\Scripts\\python.exe scripts\\e2e_http_test.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent

if __name__ == "__main__":
    sys.exit(pytest.main(["-q", str(BACKEND / "tests" / "test_api_e2e.py")]))
