from datetime import date, timedelta


def test_health_reports_mock_mode_without_keys(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["mock_mode"] is True
    assert body["integrations"] == {"speech": "mock", "intent": "rules", "payments": "mock"}


def test_seed_data_present(client):
    contacts = client.get("/api/contacts").json()
    assert len([c for c in contacts if c["name"].startswith("Rahul")]) == 2
    pending = client.get("/api/tasks", params={"bucket": "pending"}).json()
    assert {t["amount"] for t in pending} >= {350, 800, 120}


def test_create_derives_status(client):
    ready = client.post("/api/tasks", json={"recipient_name": "Asha", "upi_id": "asha@okaxis", "amount": 200}).json()
    assert ready["status"] == "READY_TO_PAY"
    no_upi = client.post("/api/tasks", json={"recipient_name": "Asha", "amount": 200}).json()
    assert no_upi["status"] == "NEEDS_RECIPIENT"
    no_amount = client.post("/api/tasks", json={"recipient_name": "Asha", "upi_id": "asha@okaxis"}).json()
    assert no_amount["status"] == "NEEDS_DETAILS"
    draft = client.post("/api/tasks", json={"purpose": "something"}).json()
    assert draft["status"] == "DRAFT"


def test_create_from_contact_fills_upi(client):
    contact = next(c for c in client.get("/api/contacts").json() if c["name"] == "Rahul Sharma")
    task = client.post("/api/tasks", json={"contact_id": contact["id"], "amount": 500}).json()
    assert task["recipient_name"] == "Rahul Sharma"
    assert task["upi_id"] == contact["upi_id"]
    assert task["status"] == "READY_TO_PAY"


def test_validation(client):
    assert client.post("/api/tasks", json={"amount": -5}).status_code == 422
    assert client.post("/api/tasks", json={"amount": 100001}).status_code == 422
    assert client.post("/api/tasks", json={"amount": 10.555}).status_code == 422
    assert client.post("/api/tasks", json={"upi_id": "not-a-upi"}).status_code == 422


def test_edit_amount_keeps_other_tasks(client):
    created = client.post("/api/tasks/bulk", json={"tasks": [
        {"recipient_name": "Veg", "upi_id": "veg@ok", "amount": 350},
        {"recipient_name": "Salon", "upi_id": "salon@ok", "amount": 800},
        {"recipient_name": "Milk", "upi_id": "milk@ok", "amount": 120},
    ]}).json()
    salon = created[1]
    updated = client.patch(f"/api/tasks/{salon['id']}", json={"amount": 900}).json()
    assert float(updated["amount"]) == 900
    others = [client.get(f"/api/tasks/{t['id']}").json() for t in (created[0], created[2])]
    assert [float(t["amount"]) for t in others] == [350, 120]
    events = client.get(f"/api/tasks/{salon['id']}").json()["events"]
    assert events[-1]["note"] == "edited: amount"


def test_edit_clearing_upi_moves_status_back(client):
    t = client.post("/api/tasks", json={"recipient_name": "A", "upi_id": "a@ok", "amount": 10}).json()
    updated = client.patch(f"/api/tasks/{t['id']}", json={"upi_id": None}).json()
    assert updated["upi_id"] is None
    assert updated["status"] == "NEEDS_RECIPIENT"


def test_reschedule_moves_bucket(client):
    t = client.post("/api/tasks", json={"recipient_name": "A", "upi_id": "a@ok", "amount": 10}).json()
    ids = lambda b: {x["id"] for x in client.get("/api/tasks", params={"bucket": b}).json()}
    assert t["id"] in ids("pending")
    later = (date.today() + timedelta(days=3)).isoformat()
    client.patch(f"/api/tasks/{t['id']}", json={"due_date": later})
    assert t["id"] in ids("upcoming")


def test_cancel_and_restore(client):
    t = client.post("/api/tasks", json={"recipient_name": "A", "upi_id": "a@ok", "amount": 10}).json()
    cancelled = client.post(f"/api/tasks/{t['id']}/cancel", json={"reason": "paid in cash"}).json()
    assert cancelled["status"] == "CANCELLED"
    assert client.patch(f"/api/tasks/{t['id']}", json={"amount": 20}).status_code == 409
    restored = client.post(f"/api/tasks/{t['id']}/restore").json()
    assert restored["status"] == "READY_TO_PAY"
    notes = [e["note"] for e in client.get(f"/api/tasks/{t['id']}").json()["events"]]
    assert notes == ["created", "cancelled: paid in cash", "restored"]


def test_paid_task_is_locked(client):
    paid = client.get("/api/tasks", params={"bucket": "paid"}).json()[0]
    assert client.patch(f"/api/tasks/{paid['id']}", json={"amount": 1}).status_code == 409
    assert client.post(f"/api/tasks/{paid['id']}/cancel").status_code == 409


def test_bulk_is_all_or_nothing(client):
    before = len(client.get("/api/tasks").json())
    r = client.post("/api/tasks/bulk", json={"tasks": [
        {"recipient_name": "Ok", "amount": 10},
        {"recipient_name": "Bad", "contact_id": 99999},
    ]})
    assert r.status_code == 404
    assert len(client.get("/api/tasks").json()) == before


def test_missing_task_404(client):
    assert client.get("/api/tasks/99999").status_code == 404
    assert client.patch("/api/tasks/99999", json={"amount": 1}).status_code == 404


def test_summary(client):
    s = client.get("/api/tasks/summary").json()
    assert s["counts"]["pending"] >= 3
    assert float(s["due_today_amount"]) >= 1270
