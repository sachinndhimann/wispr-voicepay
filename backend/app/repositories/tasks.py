"""Payment task persistence. Amounts are stored as integer paise to avoid float errors."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from ..schemas import Task, TaskDetail, TaskEvent, TaskStatus

TASK_COLUMNS = (
    "recipient_name", "contact_id", "upi_id", "amount_paise", "purpose",
    "category", "due_date", "status", "language", "source_text", "notes",
)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def to_paise(amount: Decimal | None) -> int | None:
    return None if amount is None else int((amount * 100).to_integral_value())


def from_paise(paise: int | None) -> Decimal | None:
    return None if paise is None else (Decimal(paise) / 100).quantize(Decimal("0.01"))


def _enum_value(v: Any) -> Any:
    return getattr(v, "value", v)


class TaskRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # ---- mapping -------------------------------------------------------
    @staticmethod
    def _row(row: sqlite3.Row) -> Task:
        data = dict(row)
        data["amount"] = from_paise(data.pop("amount_paise"))
        return Task(**data)

    @staticmethod
    def _to_db(fields: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key, value in fields.items():
            if key == "amount":
                out["amount_paise"] = to_paise(value)
            elif key == "due_date":
                out["due_date"] = value.isoformat() if value else None
            else:
                out[key] = _enum_value(value)
        return out

    # ---- queries -------------------------------------------------------
    def list(self, statuses: set[TaskStatus] | None = None) -> list[Task]:
        sql = "SELECT * FROM tasks"
        params: list[Any] = []
        if statuses:
            sql += f" WHERE status IN ({','.join('?' * len(statuses))})"
            params = [s.value for s in statuses]
        # Undated tasks sort last; then oldest due first.
        sql += " ORDER BY due_date IS NULL, due_date, id"
        return [self._row(r) for r in self.conn.execute(sql, params).fetchall()]

    def get(self, task_id: int) -> Task | None:
        row = self.conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        return self._row(row) if row else None

    def get_detail(self, task_id: int) -> TaskDetail | None:
        task = self.get(task_id)
        if not task:
            return None
        return TaskDetail(**task.model_dump(), events=self.events(task_id))

    def events(self, task_id: int) -> list[TaskEvent]:
        rows = self.conn.execute(
            "SELECT * FROM task_events WHERE task_id = ? ORDER BY id", (task_id,)
        ).fetchall()
        return [TaskEvent(**dict(r)) for r in rows]

    # ---- writes --------------------------------------------------------
    def create(self, fields: dict[str, Any], status: TaskStatus, note: str | None = None,
               commit: bool = True) -> Task:
        data = self._to_db(fields)
        data["status"] = status.value
        ts = now_iso()
        data["created_at"] = data["updated_at"] = ts
        cols = [c for c in (*TASK_COLUMNS, "created_at", "updated_at") if c in data]
        cur = self.conn.execute(
            f"INSERT INTO tasks ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
            [data[c] for c in cols],
        )
        self._log(cur.lastrowid, None, status, note or "created", ts)
        if commit:
            self.conn.commit()
        return self.get(cur.lastrowid)  # type: ignore[return-value]

    def update(self, task_id: int, fields: dict[str, Any], new_status: TaskStatus | None = None,
               note: str | None = None) -> Task:
        current = self.get(task_id)
        assert current is not None
        data = self._to_db(fields)
        if new_status is not None:
            data["status"] = new_status.value
        ts = now_iso()
        data["updated_at"] = ts
        assignments = ", ".join(f"{k} = ?" for k in data)
        self.conn.execute(f"UPDATE tasks SET {assignments} WHERE id = ?", [*data.values(), task_id])
        if new_status is not None and new_status != current.status:
            self._log(task_id, current.status, new_status, note, ts)
        elif fields:
            self._log(task_id, current.status, current.status, note or "edited: " + ", ".join(sorted(fields)), ts)
        self.conn.commit()
        return self.get(task_id)  # type: ignore[return-value]

    def _log(self, task_id: int, from_status: TaskStatus | None, to_status: TaskStatus,
             note: str | None, ts: str) -> None:
        self.conn.execute(
            "INSERT INTO task_events (task_id, from_status, to_status, note, created_at) VALUES (?, ?, ?, ?, ?)",
            (task_id, _enum_value(from_status), _enum_value(to_status), note, ts),
        )

    def count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
