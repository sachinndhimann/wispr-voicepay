"""Contact persistence. Swap this class to move off SQLite."""
from __future__ import annotations

import json
import sqlite3

from ..schemas import Contact


class ContactRepository:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    @staticmethod
    def _row(row: sqlite3.Row) -> Contact:
        return Contact(
            id=row["id"],
            name=row["name"],
            aliases=json.loads(row["aliases"] or "[]"),
            upi_id=row["upi_id"],
            category=row["category"],
        )

    def list(self) -> list[Contact]:
        rows = self.conn.execute("SELECT * FROM contacts ORDER BY name COLLATE NOCASE").fetchall()
        return [self._row(r) for r in rows]

    def get(self, contact_id: int) -> Contact | None:
        row = self.conn.execute("SELECT * FROM contacts WHERE id = ?", (contact_id,)).fetchone()
        return self._row(row) if row else None

    def create(self, name: str, upi_id: str | None, category: str = "other", aliases: list[str] | None = None) -> Contact:
        cur = self.conn.execute(
            "INSERT INTO contacts (name, aliases, upi_id, category) VALUES (?, ?, ?, ?)",
            (name, json.dumps(aliases or [], ensure_ascii=False), upi_id, category),
        )
        self.conn.commit()
        return self.get(cur.lastrowid)  # type: ignore[return-value]

    def count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM contacts").fetchone()[0]
