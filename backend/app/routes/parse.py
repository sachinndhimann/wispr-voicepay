"""Parse spoken/typed text into draft payment tasks.

Mounted by app.main under /api:
  POST /api/parse          text (+ drafts on screen) -> drafts, questions, reply
  POST /api/parse/select   user picked a contact on a review card
  POST /api/parse/refresh  re-validate a card after a manual edit

Drafts are not stored here. The review screen keeps them and saves the
confirmed ones through POST /api/tasks/bulk.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.services.parser import parse_utterance, refresh_task, select_contact

router = APIRouter(prefix="/parse", tags=["parse"])


def _get_conn_dependency():
    from app.db import get_conn  # provided by the app skeleton
    yield from get_conn()


def get_contacts(conn=Depends(_get_conn_dependency)) -> list[Any]:
    from app.repositories.contacts import ContactRepository
    return list(ContactRepository(conn).list())


class ParseRequest(BaseModel):
    text: str = Field("", max_length=2000)
    existing_tasks: list[dict[str, Any]] = Field(default_factory=list)
    stt_confidence: float | None = Field(None, ge=0, le=1)
    mode: Literal["auto", "new", "correct"] = "auto"
    language: Literal["en", "hi", "pa", "hinglish"] | None = None
    today: date | None = None  # for demos/tests; defaults to server date


class SelectRequest(BaseModel):
    task: dict[str, Any]
    contact_id: int
    locale: str = "en"


class RefreshRequest(BaseModel):
    task: dict[str, Any]
    locale: str = "en"


@router.post("")
def parse(req: ParseRequest, contacts: list = Depends(get_contacts)) -> dict:
    return parse_utterance(req.text, contacts, existing_tasks=req.existing_tasks, today=req.today,
                           stt_confidence=req.stt_confidence, mode=req.mode,
                           language_hint=req.language)


@router.post("/select")
def select(req: SelectRequest, contacts: list = Depends(get_contacts)) -> dict:
    try:
        return select_contact(req.task, req.contact_id, contacts, req.locale)
    except KeyError:
        raise HTTPException(404, "Contact not found")


@router.post("/refresh")
def refresh(req: RefreshRequest, contacts: list = Depends(get_contacts)) -> dict:
    return refresh_task(req.task, contacts, req.locale)
