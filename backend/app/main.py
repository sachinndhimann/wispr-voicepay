"""VoicePay API. Starts with no secrets: missing integrations fall back to mock mode."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .config import get_settings
from .db import connect, init_db
from .routes import contacts, health, parse, tasks, voice
from .seed import seed

log = logging.getLogger("voicepay")


_prepared: set[str] = set()


def prepare_db() -> None:
    """Create the schema and seed demo data once per database file in this process.

    Runs at startup and again lazily on the first request, because serverless
    hosts (Vercel) may skip the ASGI lifespan or start with an empty /tmp.
    """
    settings = get_settings()
    if settings.database_path in _prepared:
        return
    conn = connect()
    try:
        init_db(conn)
        if settings.seed_demo_data and seed(conn):
            log.info("Seeded demo contacts and payment tasks")
    finally:
        conn.close()
    _prepared.add(settings.database_path)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    prepare_db()
    mode = "MOCK MODE (payments are simulated)" if settings.mock_mode else "live integrations"
    log.warning("VoicePay API %s starting in %s; integrations=%s", __version__, mode, settings.integrations)
    yield


app = FastAPI(
    title="VoicePay API", version=__version__, lifespan=lifespan, dependencies=[Depends(prepare_db)]
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (health.router, tasks.router, contacts.router, parse.router, voice.router):
    app.include_router(r, prefix="/api")


@app.get("/")
def root():
    return {"name": "VoicePay API", "docs": "/docs", "health": "/api/health"}
