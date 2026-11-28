"""UPI handoff. VoicePay never sees a PIN or OTP: it hands the payment to a UPI app.

Flow: READY_TO_PAY -> REVIEW (user saw recipient and amount) -> HANDOFF (UPI intent opened)
-> PENDING (user came back) -> VERIFIED_PAID or FAILED, set only from the adapter's answer.

Only a mock adapter exists. It stands in for both the UPI app and the status check, and
every result it gives is labelled simulated. Coming back from a UPI app alone never marks
a payment paid.
"""
from __future__ import annotations

import sqlite3
from urllib.parse import quote, urlencode

from ..config import Settings
from ..repositories.tasks import TaskRepository
from ..schemas import Handoff, Task, TaskStatus
from .tasks import TaskError

SIMULATED_NOTE = "Simulated payment in demo mode. No money moved."


def upi_intent(task: Task) -> str:
    params = {"pa": task.upi_id, "pn": task.recipient_name or "", "am": f"{task.amount:.2f}", "cu": "INR"}
    if task.purpose:
        params["tn"] = task.purpose[:80]
    return "upi://pay?" + urlencode(params, quote_via=quote)


class PaymentService:
    def __init__(self, conn: sqlite3.Connection, settings: Settings):
        self.tasks = TaskRepository(conn)
        self.adapter = settings.integrations["payments"]

    def _get(self, task_id: int) -> Task:
        task = self.tasks.get(task_id)
        if task is None:
            raise TaskError(f"Task {task_id} not found", 404)
        return task

    def review(self, task_id: int) -> Task:
        task = self._get(task_id)
        if task.status == TaskStatus.REVIEW:
            return task
        if task.status != TaskStatus.READY_TO_PAY:
            raise TaskError("Only a payment that is ready to pay can be reviewed", 409)
        return self.tasks.update(task_id, {}, TaskStatus.REVIEW, "user reviewed recipient and amount")

    def handoff(self, task_id: int) -> Handoff:
        task = self._get(task_id)
        if task.status != TaskStatus.REVIEW:
            raise TaskError("Review the recipient and amount before opening a UPI app", 409)
        intent = upi_intent(task)
        task = self.tasks.update(task_id, {}, TaskStatus.HANDOFF, f"handed off ({self.adapter})")
        return Handoff(task=task, upi_url=intent, adapter=self.adapter, simulated=self.adapter == "mock")

    def returned(self, task_id: int) -> Task:
        """The user came back from the UPI app. That is not proof of payment."""
        task = self._get(task_id)
        if task.status == TaskStatus.PENDING:
            return task
        if task.status != TaskStatus.HANDOFF:
            raise TaskError("This payment wasn't opened in a UPI app", 409)
        return self.tasks.update(task_id, {}, TaskStatus.PENDING, "user returned from UPI app; awaiting verification")

    def simulate(self, task_id: int, outcome: str) -> Task:
        """Mock adapter only: play the UPI app's answer, then verify it."""
        if self.adapter != "mock":
            raise TaskError("Simulation is only available with the mock payment adapter", 400)
        task = self.returned(task_id)
        if outcome == "success":
            return self.tasks.update(task_id, {"notes": SIMULATED_NOTE}, TaskStatus.VERIFIED_PAID,
                                     "verified by mock adapter (simulated)")
        return self.tasks.update(task_id, {"notes": "Simulated failure in demo mode. No money moved."},
                                 TaskStatus.FAILED, "mock adapter reported failure (simulated)")
