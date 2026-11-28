from __future__ import annotations

from fastapi import APIRouter

from .. import __version__
from ..config import get_settings
from ..schemas import Health

router = APIRouter(tags=["health"])


@router.get("/health", response_model=Health)
def health():
    s = get_settings()
    return Health(status="ok", mock_mode=s.mock_mode, integrations=s.integrations, version=__version__)
