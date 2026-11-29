"""Rules-only case agent (WS5).

The agent moves a health case forward by calling a small set of approved tools
(``tools.py``), choosing the next step with a deterministic policy
(``planner.py``) and persisting every step (``runner.py``) so it resumes after a
reload or restart. There is NO language model: the planner is the deterministic
fallback and the only path. The agent cannot diagnose, prescribe, change a triage
level, share records without the family's approval, or claim an external message
was sent.
"""
