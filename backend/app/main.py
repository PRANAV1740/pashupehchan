from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .db import engine, init_db
from .identity.embedder import get_embedder
from .migrate import current_revision, head_revision, is_at_head
from .routers import animals, auth, cases, consents, coop, events, households, identify, org_ops, orgs, reminders


@asynccontextmanager
async def lifespan(app: FastAPI):
    if get_settings().auto_migrate:
        init_db()
    elif not is_at_head(engine):
        raise RuntimeError(
            f"Database schema is at {current_revision(engine)!r} but the code needs {head_revision()!r}. "
            "Run `python -m app.migrate` before starting the server."
        )
    yield


app = FastAPI(title="PashuPehchan API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,  # set PASHU_CORS_ORIGINS to the frontend URL in prod
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Idempotent-Replay"],  # lets the PWA see that a retry was de-duplicated
)

# NOTE: nose images are never served publicly (the old unauthenticated /media
# mount was removed in WS1). Identity uses the stored vectors, not the files.

app.include_router(auth.router)
app.include_router(auth.me_router)
app.include_router(households.router)
app.include_router(consents.router)
app.include_router(orgs.router)
app.include_router(org_ops.router)
app.include_router(animals.router)
app.include_router(identify.router)
app.include_router(events.router)
app.include_router(reminders.router)
app.include_router(cases.router)
app.include_router(coop.router)


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok", "embedder": get_embedder().name}
