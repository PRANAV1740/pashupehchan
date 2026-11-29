"""Application configuration.

Values come from environment variables so the same code runs against SQLite in
development and Postgres in production without edits.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
MEDIA_DIR = BACKEND_DIR / "media"


def _normalize_db_url(url: str) -> str:
    """Make a Postgres URL (e.g. Render's) work with SQLAlchemy + psycopg 3."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PASHU_", env_file=".env", extra="ignore")

    database_url: str = f"sqlite:///{(BACKEND_DIR / 'pashupehchan.db').as_posix()}"
    media_dir: str = str(MEDIA_DIR)

    # Comma-separated list of allowed CORS origins ("*" = any, fine without cookies).
    cors_origins: str = "*"
    # Persist uploaded nose images to disk? Off in production (ephemeral FS);
    # the fingerprint vectors always live in the database regardless.
    store_images: bool = True
    # Apply pending migrations at startup (single-instance deploys such as Render's
    # free tier). With this off, startup refuses to run against an out-of-date schema
    # and `python -m app.migrate` must be run first.
    auto_migrate: bool = True
    # Serverless hosting (Vercel functions). Vercel sets VERCEL=1 in every function,
    # so this is detected automatically; PASHU_SERVERLESS overrides it. In this mode
    # the engine keeps no connection pool (the database's pooler does that), images
    # are never written to disk (read-only filesystem), and a real DATABASE_URL is required.
    serverless: bool = Field(default_factory=lambda: bool(os.environ.get("VERCEL")))

    # Authentication (WS1).
    session_days: int = 30            # real sign-in sessions
    demo_session_hours: int = 12      # judge-demo sessions
    pin_max_attempts: int = 5         # failed PINs before a temporary lock
    pin_lockout_minutes: int = 15
    # The simulated-OTP "judge demo" sign-in. It only ever reaches seeded demo
    # accounts and demo data; set false to switch it off entirely.
    demo_login_enabled: bool = True

    # Identity thresholds. Tuned conservatively; fine-tune on field data later.
    match_accept_threshold: float = 0.72   # cosine similarity to call it a confident match
    match_review_threshold: float = 0.55   # below accept but above this -> send to a human
    # A confident match must also beat the runner-up by this margin; otherwise a human reviews.
    match_min_margin: float = 0.03
    # New-animal photos this similar to an enrolled animal trigger "is this the same
    # animal?" before enrolling. Also uncalibrated; same-animal photos score ~0.99 on
    # the synthetic pipeline data, different synthetic textures ~0.84.
    duplicate_threshold: float = 0.90
    # Provenance of the thresholds above, shown to users and in results. Change only
    # after calibrating on real, held-out validation data (backend/noseprint_eval).
    thresholds_source: str = "default-uncalibrated"
    quality_min_sharpness: float = 60.0    # variance-of-Laplacian floor
    quality_min_brightness: float = 40.0   # mean luma floor (0-255)
    quality_max_brightness: float = 225.0  # mean luma ceiling (0-255)
    enrol_shots: int = 5
    # Upload safety (WS3).
    max_upload_bytes: int = 8 * 1024 * 1024   # per photo
    max_enrol_files: int = 10                  # per request
    max_image_pixels: int = 40_000_000         # decompression-bomb guard
    min_image_side: int = 64

    @property
    def effective_database_url(self) -> str:
        # Render/Heroku-style DATABASE_URL (unprefixed) wins, then PASHU_DATABASE_URL,
        # then the local SQLite default.
        raw = os.environ.get("DATABASE_URL") or self.database_url
        return _normalize_db_url(raw)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()] or ["*"]

    @property
    def images_on_disk(self) -> bool:
        """Write accepted nose photos to ``media_dir``? Never on serverless hosts."""
        return self.store_images and not self.serverless

    @property
    def media_path(self) -> Path:
        p = Path(self.media_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
