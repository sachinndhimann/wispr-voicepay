import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    for key in ("SARVAM_API_KEY", "LLM_API_KEY", "PAYMENT_ADAPTER"):
        monkeypatch.delenv(key, raising=False)
    from app.main import app

    with TestClient(app) as c:
        yield c
