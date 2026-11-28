from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from ..db import get_conn
from ..repositories.contacts import ContactRepository
from ..schemas import Contact

router = APIRouter(prefix="/contacts", tags=["contacts"])


@router.get("", response_model=list[Contact])
def list_contacts(conn: sqlite3.Connection = Depends(get_conn)):
    return ContactRepository(conn).list()
