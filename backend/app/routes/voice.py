from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from ..config import get_settings
from ..schemas import TranscriptOut
from ..services.speech import SpeechError, reset_demo, transcribe

router = APIRouter(prefix="/voice", tags=["voice"])


@router.post("/transcribe", response_model=TranscriptOut)
async def transcribe_audio(request: Request):
    """Send the recorded audio as the raw request body (e.g. Content-Type: audio/webm)."""
    audio = await request.body()
    content_type = request.headers.get("content-type", "application/octet-stream")
    try:
        t = transcribe(get_settings(), audio, content_type)
    except SpeechError as e:
        raise HTTPException(status_code=e.status_code, detail={"message": e.message, "code": e.code}) from e
    return TranscriptOut(text=t.text, language_code=t.language_code, provider=t.provider, demo=t.demo)


@router.post("/demo/reset", status_code=204)
def reset_demo_lines():
    """Start the demo transcripts from the first line again (demo fallback only)."""
    reset_demo()
