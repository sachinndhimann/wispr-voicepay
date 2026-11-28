"""Vercel entrypoint for the FastAPI backend (local runs use `uvicorn app.main:app`)."""
from app.main import app

__all__ = ["app"]
