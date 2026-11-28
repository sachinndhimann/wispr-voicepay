"""Runtime settings. Everything is optional: with no env vars the app runs in mock mode."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str) -> str | None:
    value = os.getenv(name, "").strip()
    return value or None


@dataclass(frozen=True)
class Settings:
    # On Vercel only /tmp is writable, and it is wiped whenever an instance is recycled.
    database_path: str = field(
        default_factory=lambda: _env("DATABASE_PATH")
        or ("/tmp/voicepay.db" if _env("VERCEL") else "./data/voicepay.db")
    )
    seed_demo_data: bool = field(default_factory=lambda: (_env("SEED_DEMO_DATA") or "true").lower() != "false")
    sarvam_api_key: str | None = field(default_factory=lambda: _env("SARVAM_API_KEY"))
    sarvam_stt_model: str = field(default_factory=lambda: _env("SARVAM_STT_MODEL") or "saarika:v2.5")
    llm_api_key: str | None = field(default_factory=lambda: _env("LLM_API_KEY"))
    payment_adapter: str = field(default_factory=lambda: _env("PAYMENT_ADAPTER") or "mock")
    cors_origins: list[str] = field(
        default_factory=lambda: (_env("CORS_ORIGINS") or "http://localhost:3000").split(",")
    )

    @property
    def integrations(self) -> dict[str, str]:
        """Which real integrations are configured. Anything missing falls back to mock."""
        return {
            "speech": "sarvam" if self.sarvam_api_key else "mock",
            "intent": "llm" if self.llm_api_key else "rules",
            "payments": self.payment_adapter if self.payment_adapter != "mock" else "mock",
        }

    @property
    def mock_mode(self) -> bool:
        # Payments are always simulated in this prototype, so mock mode stays on
        # until a real, verified payment adapter exists.
        return self.integrations["payments"] == "mock"


def get_settings() -> Settings:
    return Settings()
