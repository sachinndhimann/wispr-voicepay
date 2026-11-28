"""Business rules for payment tasks: status derivation, edit locks and inbox buckets.

Safety rules from the spec live here, not in the routes:
- a task is only READY_TO_PAY when it has a recipient, a UPI ID and an amount;
- tasks in flight (HANDOFF/PENDING) or closed (CANCELLED/VERIFIED_PAID) can't be edited;
- nothing in this module ever sets VERIFIED_PAID; only the payment adapter's
  answer can (see services/payments.py).
"""
from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal

from ..repositories.contacts import ContactRepository
from ..repositories.tasks import TaskRepository
from ..schemas import (
    LOCKED_STATUSES, OPEN_STATUSES, Bucket, Summary, Task, TaskCreate, TaskStatus, TaskUpdate,
)

# Statuses derived from the fields. Others are set by explicit actions only.
DERIVED_STATUSES = {
    TaskStatus.DRAFT, TaskStatus.NEEDS_RECIPIENT, TaskStatus.NEEDS_DETAILS, TaskStatus.READY_TO_PAY,
}


class TaskError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def derive_status(recipient_name: str | None, upi_id: str | None, amount: Decimal | None) -> TaskStatus:
    """Work out where an editable task stands from its fields."""
    if not recipient_name and not upi_id:
        return TaskStatus.NEEDS_RECIPIENT if amount else TaskStatus.DRAFT
    if not upi_id:
        return TaskStatus.NEEDS_RECIPIENT
    if amount is None:
        return TaskStatus.NEEDS_DETAILS
    return TaskStatus.READY_TO_PAY


def bucket_for(task: Task, today: date | None = None) -> Bucket:
    today = today or date.today()
    if task.status == TaskStatus.VERIFIED_PAID:
        return Bucket.paid
    if task.status == TaskStatus.FAILED:
        return Bucket.failed
    if task.status == TaskStatus.CANCELLED:
        return Bucket.cancelled
    if task.due_date and task.due_date > today:
        return Bucket.upcoming
    return Bucket.pending


class TaskService:
    def __init__(self, conn: sqlite3.Connection):
        self.tasks = TaskRepository(conn)
        self.contacts = ContactRepository(conn)
        self.conn = conn

    def _apply_contact(self, fields: dict) -> dict:
        """When a saved contact is linked, fill in its name and UPI ID if missing."""
        contact_id = fields.get("contact_id")
        if contact_id is None:
            return fields
        contact = self.contacts.get(contact_id)
        if contact is None:
            raise TaskError(f"Contact {contact_id} not found", 404)
        fields.setdefault("recipient_name", None)
        fields.setdefault("upi_id", None)
        if not fields["recipient_name"]:
            fields["recipient_name"] = contact.name
        if not fields["upi_id"]:
            fields["upi_id"] = contact.upi_id
        return fields

    # ---- reads -----------------------------------------------------------
    def list(self, bucket: Bucket | None = None, status: TaskStatus | None = None) -> list[Task]:
        items = self.tasks.list({status} if status else None)
        if bucket:
            today = date.today()
            items = [t for t in items if bucket_for(t, today) == bucket]
        return items

    def get(self, task_id: int):
        detail = self.tasks.get_detail(task_id)
        if detail is None:
            raise TaskError(f"Task {task_id} not found", 404)
        return detail

    # ---- writes ----------------------------------------------------------
    def create(self, payload: TaskCreate, commit: bool = True) -> Task:
        fields = self._apply_contact(payload.model_dump())
        status = derive_status(fields["recipient_name"], fields["upi_id"], fields["amount"])
        return self.tasks.create(fields, status, commit=commit)

    def create_many(self, payloads: list[TaskCreate]) -> list[Task]:
        try:
            created = [self.create(p, commit=False) for p in payloads]
            self.conn.commit()
            return created
        except Exception:
            self.conn.rollback()
            raise

    def update(self, task_id: int, payload: TaskUpdate) -> Task:
        current = self.tasks.get(task_id)
        if current is None:
            raise TaskError(f"Task {task_id} not found", 404)
        if current.status in LOCKED_STATUSES:
            raise TaskError(
                f"A {current.status.value.replace('_', ' ').lower()} payment can't be edited", 409
            )
        changes = payload.model_dump(exclude_unset=True)
        if "category" in changes and changes["category"] is None:
            del changes["category"]
        if "contact_id" in changes:
            if changes["contact_id"] is None:
                pass  # unlinking keeps the typed name/UPI unless they were also sent
            else:
                contact = self.contacts.get(changes["contact_id"])
                if contact is None:
                    raise TaskError(f"Contact {changes['contact_id']} not found", 404)
                changes.setdefault("recipient_name", contact.name)
                changes.setdefault("upi_id", contact.upi_id)
        if not changes:
            return current

        merged = current.model_dump() | changes
        new_status = None
        if current.status in DERIVED_STATUSES | {TaskStatus.REVIEW, TaskStatus.FAILED}:
            # Any edit sends a task back through the checks, so a reviewed or
            # failed payment has to be reviewed again before handoff.
            new_status = derive_status(merged["recipient_name"], merged["upi_id"], merged["amount"])
        return self.tasks.update(task_id, changes, new_status)

    def cancel(self, task_id: int, reason: str | None = None) -> Task:
        current = self.tasks.get(task_id)
        if current is None:
            raise TaskError(f"Task {task_id} not found", 404)
        if current.status == TaskStatus.CANCELLED:
            return current
        if current.status == TaskStatus.VERIFIED_PAID:
            raise TaskError("A paid payment can't be cancelled", 409)
        if current.status in {TaskStatus.HANDOFF, TaskStatus.PENDING}:
            raise TaskError(
                "This payment was handed to a UPI app. Check the app before cancelling here.", 409
            )
        note = "cancelled" + (f": {reason}" if reason else "")
        return self.tasks.update(task_id, {}, TaskStatus.CANCELLED, note)

    def restore(self, task_id: int) -> Task:
        current = self.tasks.get(task_id)
        if current is None:
            raise TaskError(f"Task {task_id} not found", 404)
        if current.status != TaskStatus.CANCELLED:
            raise TaskError("Only cancelled payments can be restored", 409)
        status = derive_status(current.recipient_name, current.upi_id, current.amount)
        return self.tasks.update(task_id, {}, status, "restored")

    # ---- summary ---------------------------------------------------------
    def summary(self) -> Summary:
        today = date.today()
        items = self.tasks.list()
        counts = {b.value: 0 for b in Bucket}
        due_today = open_total = paid_month = Decimal("0")
        by_category: dict[str, Decimal] = {}
        for t in items:
            counts[bucket_for(t, today).value] += 1
            amount = t.amount or Decimal("0")
            if t.status in OPEN_STATUSES:
                open_total += amount
                if t.due_date and t.due_date <= today:
                    due_today += amount
            if t.status == TaskStatus.VERIFIED_PAID and t.updated_at.date().replace(day=1) == today.replace(day=1):
                paid_month += amount
                cat = t.category.value
                by_category[cat] = by_category.get(cat, Decimal("0")) + amount
        return Summary(
            counts=counts,
            due_today_amount=due_today,
            open_amount=open_total,
            paid_this_month_amount=paid_month,
            by_category=by_category,
        )
