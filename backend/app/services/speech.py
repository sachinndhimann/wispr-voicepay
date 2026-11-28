"""Speech to text. Sarvam when SARVAM_API_KEY is set, a labelled demo fallback otherwise.

The demo fallback cannot understand audio. It exists so the voice flow (mic, listening
state, transcript review) can be shown without keys: it returns the scripted demo lines
in order and marks every result `demo=True` so the UI can say so.
"""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass

from ..config import Settings

SARVAM_STT_URL = "https://api.sarvam.ai/speech-to-text"
MIN_AUDIO_BYTES = 2_000  # anything smaller is a tap with no speech
MAX_AUDIO_BYTES = 10_000_000

# Lines from the spec's demo scenarios, in the order the demo walks through them.
DEMO_LINES = [
    "Aaj sabzi wale ko 350, salon ko 800 aur doodh wale ko 120 rupaye dene hain",
    "Rahul ko 500 bhi bhejne hain",
    "salon wala 800 nahi 900",
    "Sabzi wale ko pay kar do",
]


class SpeechError(Exception):
    def __init__(self, message: str, code: str, status_code: int = 422):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code


@dataclass
class Transcript:
    text: str
    language_code: str | None
    provider: str
    demo: bool
    confidence: float | None = None


class DemoSpeech:
    """Cycles through DEMO_LINES. Never claims to have understood real audio."""

    def __init__(self) -> None:
        self._next = 0
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._next = 0

    def transcribe(self, audio: bytes, content_type: str) -> Transcript:
        with self._lock:
            text = DEMO_LINES[self._next % len(DEMO_LINES)]
            self._next += 1
        return Transcript(text=text, language_code="hi-IN", provider="demo", demo=True)


class SarvamSpeech:
    def __init__(self, api_key: str, model: str = "saarika:v2.5"):
        self.api_key = api_key
        self.model = model

    def transcribe(self, audio: bytes, content_type: str) -> Transcript:
        boundary = uuid.uuid4().hex
        ext = "webm" if "webm" in content_type else "ogg" if "ogg" in content_type else "wav"
        parts = []
        for name, value in (("model", self.model), ("language_code", "unknown")):
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode())
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="speech.{ext}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n".encode() + audio + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode())
        req = urllib.request.Request(
            SARVAM_STT_URL,
            data=b"".join(parts),
            method="POST",
            headers={"api-subscription-key": self.api_key, "Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                body = json.loads(res.read())
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            raise SpeechError("Couldn't reach the speech service. You can type instead.", "network", 502) from e
        text = (body.get("transcript") or "").strip()
        if not text:
            raise SpeechError("I couldn't hear that clearly. Please say it again, or type it.", "unclear")
        return Transcript(text=text, language_code=body.get("language_code"), provider="sarvam", demo=False)


_demo = DemoSpeech()


def get_speech(settings: Settings):
    if settings.sarvam_api_key:
        return SarvamSpeech(settings.sarvam_api_key, settings.sarvam_stt_model)
    return _demo


def transcribe(settings: Settings, audio: bytes, content_type: str) -> Transcript:
    if len(audio) < MIN_AUDIO_BYTES:
        raise SpeechError("I didn't hear anything. Tap the mic and speak, or type instead.", "silence")
    if len(audio) > MAX_AUDIO_BYTES:
        raise SpeechError("That recording is too long. Try a shorter sentence.", "too_long", 413)
    return get_speech(settings).transcribe(audio, content_type)


def reset_demo() -> None:
    _demo.reset()
