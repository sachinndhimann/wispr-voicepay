def _ready(client, amount=350):
    return client.post("/api/tasks", json={"recipient_name": "Ramesh", "upi_id": "ramesh.veg@okaxis",
                                           "amount": amount, "purpose": "Vegetables"}).json()


def test_handoff_requires_review(client):
    t = _ready(client)
    assert client.post(f"/api/tasks/{t['id']}/handoff").status_code == 409
    reviewed = client.post(f"/api/tasks/{t['id']}/review").json()
    assert reviewed["status"] == "REVIEW"
    h = client.post(f"/api/tasks/{t['id']}/handoff").json()
    assert h["task"]["status"] == "HANDOFF"
    assert h["simulated"] is True and h["adapter"] == "mock"
    assert h["upi_url"].startswith("upi://pay?pa=ramesh.veg%40okaxis") and "am=350.00" in h["upi_url"]


def test_only_ready_tasks_can_be_reviewed(client):
    t = client.post("/api/tasks", json={"recipient_name": "Asha", "amount": 200}).json()  # no UPI ID
    assert client.post(f"/api/tasks/{t['id']}/review").status_code == 409


def test_returning_from_upi_app_is_pending_not_paid(client):
    t = _ready(client)
    client.post(f"/api/tasks/{t['id']}/review")
    client.post(f"/api/tasks/{t['id']}/handoff")
    back = client.post(f"/api/tasks/{t['id']}/returned").json()
    assert back["status"] == "PENDING"
    assert client.patch(f"/api/tasks/{t['id']}", json={"amount": 1}).status_code == 409
    assert client.post(f"/api/tasks/{t['id']}/cancel").status_code == 409


def test_simulated_success_is_labelled(client):
    t = _ready(client)
    client.post(f"/api/tasks/{t['id']}/review")
    client.post(f"/api/tasks/{t['id']}/handoff")
    paid = client.post(f"/api/tasks/{t['id']}/simulate", json={"outcome": "success"}).json()
    assert paid["status"] == "VERIFIED_PAID"
    assert "Simulated" in paid["notes"]
    notes = [e["note"] for e in client.get(f"/api/tasks/{t['id']}").json()["events"]]
    assert notes[-2:] == ["user returned from UPI app; awaiting verification", "verified by mock adapter (simulated)"]
    assert t["id"] in {x["id"] for x in client.get("/api/tasks", params={"bucket": "paid"}).json()}


def test_simulated_failure(client):
    t = _ready(client)
    client.post(f"/api/tasks/{t['id']}/review")
    client.post(f"/api/tasks/{t['id']}/handoff")
    failed = client.post(f"/api/tasks/{t['id']}/simulate", json={"outcome": "failure"}).json()
    assert failed["status"] == "FAILED"


def test_cannot_simulate_without_handoff(client):
    t = _ready(client)
    assert client.post(f"/api/tasks/{t['id']}/simulate", json={"outcome": "success"}).status_code == 409


def test_voice_demo_transcripts_in_order(client):
    client.post("/api/voice/demo/reset")
    audio = b"\x1a\x45\xdf\xa3" + b"\0" * 4000
    first = client.post("/api/voice/transcribe", content=audio, headers={"Content-Type": "audio/webm"}).json()
    assert first["demo"] is True and first["provider"] == "demo"
    assert first["text"].startswith("Aaj sabzi wale ko 350")
    second = client.post("/api/voice/transcribe", content=audio, headers={"Content-Type": "audio/webm"}).json()
    assert second["text"] == "Rahul ko 500 bhi bhejne hain"


def test_voice_silence(client):
    r = client.post("/api/voice/transcribe", content=b"tiny", headers={"Content-Type": "audio/webm"})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "silence"
