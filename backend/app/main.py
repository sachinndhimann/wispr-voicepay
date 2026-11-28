"""VoicePay API. Starts with no secrets: missing integrations fall back to mock mode."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .config import get_settings
from .db import connect, init_db
from .routes import contacts, health, parse, tasks, voice
from .seed import seed

log = logging.getLogger("voicepay")


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    conn = connect()
    try:
        init_db(conn)
        if settings.seed_demo_data and seed(conn):
            log.info("Seeded demo contacts and payment tasks")
    finally:
        conn.close()
    mode = "MOCK MODE (payments are simulated)" if settings.mock_mode else "live integrations"
    log.warning("VoicePay API %s starting in %s; integrations=%s", __version__, mode, settings.integrations)
    yield


app = FastAPI(title="VoicePay API", version=__version__, lifespan=lifespan)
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
