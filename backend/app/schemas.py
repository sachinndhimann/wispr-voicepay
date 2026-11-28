"""API schemas and the payment task state model."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum

from typing import Annotated, Literal

from pydantic import BaseModel, Field, PlainSerializer, field_validator

# UPI per-transaction limit for most person-to-person payments.
MAX_AMOUNT_RUPEES = Decimal("100000")

# Amounts are exact Decimals inside the API but go out as JSON numbers.
Rupees = Annotated[Decimal, PlainSerializer(lambda v: float(v), return_type=float, when_used="json")]


class TaskStatus(str, Enum):
    DRAFT = "DRAFT"
    NEEDS_RECIPIENT = "NEEDS_RECIPIENT"
    NEEDS_DETAILS = "NEEDS_DETAILS"
    READY_TO_PAY = "READY_TO_PAY"
    REVIEW = "REVIEW"
    HANDOFF = "HANDOFF"
    PENDING = "PENDING"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    VERIFIED_PAID = "VERIFIED_PAID"


# Statuses the inbox treats as "still to do".
OPEN_STATUSES = {
    TaskStatus.DRAFT,
    TaskStatus.NEEDS_RECIPIENT,
    TaskStatus.NEEDS_DETAILS,
    TaskStatus.READY_TO_PAY,
    TaskStatus.REVIEW,
    TaskStatus.HANDOFF,
    TaskStatus.PENDING,
}
# Statuses where details are locked: money may be in flight or the task is closed.
LOCKED_STATUSES = {
    TaskStatus.HANDOFF,
    TaskStatus.PENDING,
    TaskStatus.CANCELLED,
    TaskStatus.VERIFIED_PAID,
}


class Category(str, Enum):
    groceries = "groceries"
    dairy = "dairy"
    personal_care = "personal_care"
    utilities = "utilities"
    rent = "rent"
    household_help = "household_help"
    transport = "transport"
    education = "education"
    health = "health"
    other = "other"


class Language(str, Enum):
    en = "en"
    hi = "hi"
    pa = "pa"
    hinglish = "hinglish"


class Bucket(str, Enum):
    pending = "pending"
    upcoming = "upcoming"
    paid = "paid"
    failed = "failed"
    cancelled = "cancelled"


def _strip_blank(value):
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def _valid_amount(v: Decimal | None) -> Decimal | None:
    if v is None:
        return v
    if v <= 0:
        raise ValueError("amount must be greater than zero")
    if v > MAX_AMOUNT_RUPEES:
        raise ValueError(f"amount must be at most ₹{MAX_AMOUNT_RUPEES:,}")
    if v.as_tuple().exponent < -2:
        raise ValueError("amount can have at most 2 decimal places")
    return v


def _valid_upi(v: str | None) -> str | None:
    if v is None:
        return v
    handle, sep, provider = v.partition("@")
    if not sep or not handle or not provider or " " in v:
        raise ValueError("UPI ID should look like name@bank")
    return v.lower()


class TaskFields(BaseModel):
    """Editable fields shared by create and read."""

    recipient_name: str | None = Field(default=None, max_length=120)
    contact_id: int | None = None
    upi_id: str | None = Field(default=None, max_length=120)
    amount: Rupees | None = Field(default=None, description="Rupees, up to 2 decimals")
    purpose: str | None = Field(default=None, max_length=200)
    category: Category = Category.other
    due_date: date | None = None
    language: Language | None = None
    source_text: str | None = Field(default=None, max_length=2000)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("recipient_name", "upi_id", "purpose", "source_text", "notes", mode="before")
    @classmethod
    def _strip(cls, v):
        return _strip_blank(v)

    @field_validator("amount")
    @classmethod
    def _amount(cls, v):
        return _valid_amount(v)

    @field_validator("upi_id")
    @classmethod
    def _upi(cls, v):
        return _valid_upi(v)


class TaskCreate(TaskFields):
    pass


class TaskBulkCreate(BaseModel):
    tasks: list[TaskCreate] = Field(min_length=1, max_length=20)


class TaskUpdate(BaseModel):
    """Partial update. Only fields present in the request body are changed;
    sending null clears a field."""

    recipient_name: str | None = Field(default=None, max_length=120)
    contact_id: int | None = None
    upi_id: str | None = Field(default=None, max_length=120)
    amount: Decimal | None = None
    purpose: str | None = Field(default=None, max_length=200)
    category: Category | None = None
    due_date: date | None = None
    language: Language | None = None
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("recipient_name", "upi_id", "purpose", "notes", mode="before")
    @classmethod
    def _strip(cls, v):
        return _strip_blank(v)

    @field_validator("amount")
    @classmethod
    def _amount(cls, v):
        return _valid_amount(v)

    @field_validator("upi_id")
    @classmethod
    def _upi(cls, v):
        return _valid_upi(v)


class TaskCancel(BaseModel):
    reason: str | None = Field(default=None, max_length=200)


class Task(TaskFields):
    id: int
    status: TaskStatus
    created_at: datetime
    updated_at: datetime


class TaskEvent(BaseModel):
    id: int
    task_id: int
    from_status: TaskStatus | None
    to_status: TaskStatus
    note: str | None
    created_at: datetime


class TaskDetail(Task):
    events: list[TaskEvent]


class Contact(BaseModel):
    id: int
    name: str
    aliases: list[str]
    upi_id: str | None
    category: Category


class Summary(BaseModel):
    counts: dict[str, int]
    due_today_amount: Rupees
    open_amount: Rupees
    paid_this_month_amount: Rupees
    by_category: dict[str, Rupees]


class Health(BaseModel):
    status: str
    mock_mode: bool
    integrations: dict[str, str]
    version: str


class Handoff(BaseModel):
    task: Task
    upi_url: str
    adapter: str
    simulated: bool


class SimulateOutcome(BaseModel):
    outcome: Literal["success", "failure"]


class TranscriptOut(BaseModel):
    text: str
    language_code: str | None = None
    provider: str
    demo: bool
