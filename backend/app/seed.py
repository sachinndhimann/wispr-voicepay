"""Demo data so the app is useful the moment it starts. Runs only on an empty database."""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from decimal import Decimal

from .repositories.contacts import ContactRepository
from .repositories.tasks import TaskRepository
from .schemas import TaskStatus

CONTACTS = [
    # name, upi_id, category, aliases (how people actually say them)
    ("Ramesh Sabzi Wala", "ramesh.veg@okaxis", "groceries", ["sabzi wala", "sabzi wale", "vegetable vendor", "sabziwala"]),
    ("Gopal Doodh Wala", "gopal.dairy@oksbi", "dairy", ["doodh wala", "doodh wale", "milkman", "dudh wala"]),
    ("Glamour Salon", "glamoursalon@ybl", "personal_care", ["salon", "parlour", "nai"]),
    ("Rahul Sharma", "rahul.sharma@okhdfcbank", "other", ["rahul"]),
    ("Rahul Verma", "rahulverma92@paytm", "other", ["rahul"]),
    ("Sunita Didi", "sunita.help@okicici", "household_help", ["kaamwali", "maid", "sunita"]),
    ("Gurpreet Kaur", "gurpreet.kaur@okaxis", "other", ["gurpreet", "preet"]),
    ("Sharma Kirana Store", None, "groceries", ["kirana", "kirana wale", "general store"]),
]


def seed(conn: sqlite3.Connection) -> bool:
    contacts = ContactRepository(conn)
    tasks = TaskRepository(conn)
    if contacts.count() or tasks.count():
        return False

    ids = {}
    for name, upi, category, aliases in CONTACTS:
        ids[name] = contacts.create(name, upi, category, aliases).id

    today = date.today()

    def add(name, amount, purpose, category, due, status, language, source, notes=None, contact=True):
        c = next((x for x in CONTACTS if x[0] == name), None)
        fields = {
            "recipient_name": name,
            "contact_id": ids.get(name) if contact else None,
            "upi_id": c[1] if c else None,
            "amount": Decimal(amount) if amount is not None else None,
            "purpose": purpose,
            "category": category,
            "due_date": due,
            "language": language,
            "source_text": source,
            "notes": notes,
        }
        tasks.create(fields, status, note="demo seed", commit=False)

    utterance = "Aaj sabzi wale ko 350, salon ko 800 aur doodh wale ko 120 rupaye dene hain."
    add("Ramesh Sabzi Wala", "350", "Vegetables", "groceries", today, TaskStatus.READY_TO_PAY, "hinglish", utterance)
    add("Glamour Salon", "800", "Haircut", "personal_care", today, TaskStatus.READY_TO_PAY, "hinglish", utterance)
    add("Gopal Doodh Wala", "120", "Milk", "dairy", today, TaskStatus.READY_TO_PAY, "hinglish", utterance)
    add("Sharma Kirana Store", "1240", "Monthly ration", "groceries", today + timedelta(days=2),
        TaskStatus.NEEDS_RECIPIENT, "hi", "Kirana wale ka 1240 ka hisaab parson tak dena hai",
        notes="UPI ID not saved yet")
    add("Sunita Didi", "4500", "Monthly salary", "household_help", today + timedelta(days=5),
        TaskStatus.READY_TO_PAY, "hi", "Sunita didi ki salary 4500 is mahine ki paanch tareekh ko")
    add("Gurpreet Kaur", None, "Kitty party share", "other", today + timedelta(days=7),
        TaskStatus.NEEDS_DETAILS, "pa", "Gurpreet nu kitty da paisa dena hai, agle hafte")
    add("Gopal Doodh Wala", "3600", "Milk for last month", "dairy", today - timedelta(days=6),
        TaskStatus.VERIFIED_PAID, "hinglish", "Doodh wale ka pichle mahine ka 3600",
        notes="Demo history: seeded as already verified")
    add("Glamour Salon", "650", "Hair spa", "personal_care", today - timedelta(days=3),
        TaskStatus.FAILED, "en", "Pay the salon 650 for the hair spa",
        notes="Demo history: UPI app reported a failure")
    add("Rahul Verma", "500", "Cricket kit share", "other", today - timedelta(days=10),
        TaskStatus.CANCELLED, "hinglish", "Rahul ko 500 bhejne hain",
        notes="Demo history: cancelled by user")
    conn.commit()
    return True
