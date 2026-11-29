"""Reminder rules engine test via the HTTP API.

Since WS1 every route requires sign-in, so this script now runs the maintained
pytest versions (tests/test_reminders.py and, from WS2, tests/test_events_reminders.py).

Run:  .venv\\Scripts\\python.exe scripts\\reminders_test.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent.parent / "tests"

if __name__ == "__main__":
    targets = [str(p) for p in (TESTS / "test_reminders.py", TESTS / "test_events_reminders.py") if p.exists()]
    sys.exit(pytest.main(["-q", *targets]))
