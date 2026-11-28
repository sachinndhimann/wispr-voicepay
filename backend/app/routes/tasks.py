from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from ..db import get_conn
from ..config import get_settings
from ..schemas import (
    Bucket, Handoff, SimulateOutcome, Summary, Task, TaskBulkCreate, TaskCancel, TaskCreate, TaskDetail, TaskStatus,
    TaskUpdate,
)
from ..services.payments import PaymentService
from ..services.tasks import TaskError, TaskService

router = APIRouter(prefix="/tasks", tags=["tasks"])


def service(conn: sqlite3.Connection = Depends(get_conn)) -> TaskService:
    return TaskService(conn)


def _run(fn, *args):
    try:
        return fn(*args)
    except TaskError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message) from e


@router.get("", response_model=list[Task])
def list_tasks(
    bucket: Bucket | None = Query(default=None, description="Inbox tab"),
    status: TaskStatus | None = None,
    svc: TaskService = Depends(service),
):
    return svc.list(bucket, status)


@router.get("/summary", response_model=Summary)
def summary(svc: TaskService = Depends(service)):
    return svc.summary()


@router.post("", response_model=Task, status_code=201)
def create_task(payload: TaskCreate, svc: TaskService = Depends(service)):
    return _run(svc.create, payload)


@router.post("/bulk", response_model=list[Task], status_code=201)
def create_tasks(payload: TaskBulkCreate, svc: TaskService = Depends(service)):
    """Save several tasks at once (e.g. all payments from one utterance). All or nothing."""
    return _run(svc.create_many, payload.tasks)


@router.get("/{task_id}", response_model=TaskDetail)
def get_task(task_id: int, svc: TaskService = Depends(service)):
    return _run(svc.get, task_id)


@router.patch("/{task_id}", response_model=Task)
def update_task(task_id: int, payload: TaskUpdate, svc: TaskService = Depends(service)):
    return _run(svc.update, task_id, payload)


@router.post("/{task_id}/cancel", response_model=Task)
def cancel_task(task_id: int, payload: TaskCancel | None = None, svc: TaskService = Depends(service)):
    return _run(svc.cancel, task_id, payload.reason if payload else None)


@router.post("/{task_id}/restore", response_model=Task)
def restore_task(task_id: int, svc: TaskService = Depends(service)):
    return _run(svc.restore, task_id)


# ---- payment handoff ---------------------------------------------------------
def payments(conn: sqlite3.Connection = Depends(get_conn)) -> PaymentService:
    return PaymentService(conn, get_settings())


@router.post("/{task_id}/review", response_model=Task)
def review_task(task_id: int, svc: PaymentService = Depends(payments)):
    """The user has seen the recipient, UPI ID and amount and wants to pay."""
    return _run(svc.review, task_id)


@router.post("/{task_id}/handoff", response_model=Handoff)
def handoff_task(task_id: int, svc: PaymentService = Depends(payments)):
    """Open the payment in a UPI app. Returns the upi:// link."""
    return _run(svc.handoff, task_id)


@router.post("/{task_id}/returned", response_model=Task)
def returned_task(task_id: int, svc: PaymentService = Depends(payments)):
    """The user came back from the UPI app. Marks it pending, never paid."""
    return _run(svc.returned, task_id)


@router.post("/{task_id}/simulate", response_model=Task)
def simulate_task(task_id: int, payload: SimulateOutcome, svc: PaymentService = Depends(payments)):
    """Mock adapter only: simulate the UPI app's result and verify it."""
    return _run(svc.simulate, task_id, payload.outcome)
