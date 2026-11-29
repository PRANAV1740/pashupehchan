"""Authentication, sessions and access control (WS1).

* ``pins``     – PIN hashing (stdlib PBKDF2) and lockout.
* ``sessions`` – opaque bearer tokens; only their SHA-256 hash is stored.
* ``access``   – the single place that decides who may read/write a household.
* ``deps``     – FastAPI dependencies used by every protected route.
"""
