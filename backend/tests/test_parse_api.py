"""End-to-end: parse -> correct -> pick contact -> bulk save, against the seeded app."""


def test_parse_correct_select_and_save(client):
    r = client.post("/api/parse", json={
        "text": "Aaj sabzi wale ko 350, salon ko 800 aur Rahul ko 120 rupaye dene hain",
        "today": "2026-11-27"}).json()
    assert [t["amount"] for t in r["tasks"]] == [350, 800, 120]
    assert [t["recipient_name"] for t in r["tasks"][:2]] == ["Ramesh Sabzi Wala", "Glamour Salon"]
    rahul = r["tasks"][2]
    assert rahul["status"] == "NEEDS_RECIPIENT" and rahul["contact_id"] is None
    assert {c["name"] for c in rahul["candidates"]} == {"Rahul Sharma", "Rahul Verma"}

    r2 = client.post("/api/parse", json={"text": "salon wala 800 nahi 900", "existing_tasks": r["tasks"]}).json()
    assert r2["intent"] == "correction"
    assert [t["amount"] for t in r2["tasks"]] == [350, 900, 120]

    picked = client.post("/api/parse/select", json={"task": r2["tasks"][2], "contact_id": rahul["candidates"][0]["contact_id"],
                                                    "locale": r["locale"]}).json()
    assert picked["task"]["upi_id"]
    drafts = r2["tasks"][:2] + [picked["task"]]

    saved = client.post("/api/tasks/bulk", json={"tasks": drafts})
    assert saved.status_code in (200, 201), saved.text
    body = saved.json()
    assert [t["amount"] for t in body] == [350, 900, 120]
    assert all(t["status"] == "READY_TO_PAY" for t in body)


def test_ambiguous_draft_saves_as_needs_recipient(client):
    r = client.post("/api/parse", json={"text": "Rahul ko 500 bhejne hain"}).json()
    saved = client.post("/api/tasks/bulk", json={"tasks": r["tasks"]}).json()
    assert saved[0]["status"] == "NEEDS_RECIPIENT" and saved[0]["upi_id"] is None


def test_select_unknown_contact_404(client):
    r = client.post("/api/parse", json={"text": "Rahul ko 500"}).json()
    resp = client.post("/api/parse/select", json={"task": r["tasks"][0], "contact_id": 999})
    assert resp.status_code == 404


def test_empty_text_keeps_drafts(client):
    r = client.post("/api/parse", json={"text": "salon ko 800"}).json()
    r2 = client.post("/api/parse", json={"text": "", "existing_tasks": r["tasks"]}).json()
    assert r2["tasks"] == r["tasks"] and r2["intent"] == "unclear"


def test_refresh_after_manual_edit(client):
    r = client.post("/api/parse", json={"text": "Pappu ko 300"}).json()
    t = r["tasks"][0]
    t["recipient_name"] = "Gurpreet"
    out = client.post("/api/parse/refresh", json={"task": t}).json()
    assert out["task"]["recipient_name"] == "Gurpreet Kaur" and out["task"]["status"] == "READY_TO_PAY"
