from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, AwareDatetime, ConfigDict, Field, StrictBool, field_validator, model_validator

Interest = Literal["high", "medium", "low", "unknown"]
Outcome = Literal["answered", "no_answer", "callback", "not_interested"]
RETRY = timedelta(hours=4)


class Lead(BaseModel):
    id: str
    name: str
    masked_phone: str
    loan_amount_inr: int = Field(gt=0)
    loan_type: str
    source: str
    status: Literal["new", "contacted", "no_answer", "callback", "not_interested", "opted_out"]
    interest_level: Interest
    opted_out: bool = False
    follow_up_at: AwareDatetime | None = None
    last_contact_at: AwareDatetime | None = None
    created_at: AwareDatetime
    updated_at: AwareDatetime
    version: int = 0

    @property
    def excluded(self):
        return self.opted_out or self.status in ("not_interested", "opted_out")


class CallFields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,100}$")
    outcome: Outcome
    rough_notes: str = Field(max_length=4000)
    summary: str | None = Field(None, max_length=240, pattern=r"^[^\r\n]*$")
    interest_level: Interest | None = None
    next_action: str | None = Field(None, max_length=240)
    follow_up_at: AwareDatetime | None = None
    opted_out: StrictBool = False

    @field_validator("follow_up_at", mode="before")
    @classmethod
    def require_timestamp(cls, value):
        if value is not None and not isinstance(value, datetime):
            if not isinstance(value, str) or "T" not in value:
                raise ValueError("Provide an ISO timestamp with timezone")
        return value

    @field_validator("follow_up_at")
    @classmethod
    def utc(cls, value):
        return value.astimezone(UTC) if value else None


class CallInput(CallFields):
    expected_version: int = Field(strict=True, ge=0)

    @model_validator(mode="after")
    def check_schedule(self):
        if self.opted_out or self.outcome == "not_interested":
            if self.follow_up_at:
                raise ValueError("An opt-out cannot have a follow-up")
        elif self.outcome == "callback" and not self.follow_up_at:
            raise ValueError("Callback requires a follow-up")
        return self


class Call(CallFields):
    lead_id: str
    created_at: AwareDatetime
    interest_level: Interest


class Saved(BaseModel):
    call: Call
    lead: Lead


class Entry(Saved):
    request: CallInput | None = None


def record(lead: Lead, data: CallInput, now: datetime) -> Entry:
    if data.opted_out:
        status = "opted_out"
    elif data.follow_up_at:
        status = "callback"
    elif data.outcome == "answered":
        status = "contacted"
    else:
        status = data.outcome
    updated = lead.model_copy(update=dict(
        status=status, opted_out=data.opted_out or data.outcome == "not_interested",
        interest_level=data.interest_level or lead.interest_level,
        follow_up_at=data.follow_up_at, last_contact_at=now,
        updated_at=now, version=lead.version + 1,
    ))
    fields = data.model_dump(exclude={"expected_version", "interest_level", "opted_out"})
    call = Call(**fields, lead_id=lead.id, created_at=now,
                interest_level=updated.interest_level, opted_out=updated.opted_out)
    return Entry(call=call, lead=updated, request=data)


class Ranked(Lead):
    actionable: bool
    ranking_reason: str
    read_only: bool


def priority(lead: Lead, now: datetime) -> tuple[int, str]:
    if lead.excluded:
        return 7, "Not interested" if lead.status == "not_interested" else "Opted out"
    if lead.follow_up_at:
        if lead.follow_up_at > now:
            return 6, "Scheduled for later"
        if lead.follow_up_at < now:
            return 0, "Callback overdue"
        return 1, "Callback due now"
    if lead.last_contact_at and lead.last_contact_at + RETRY > now:
        return 5, "Recently contacted · retry last"
    if lead.interest_level == "high":
        return 2, "High interest"
    if lead.interest_level == "medium":
        return 3, "Medium interest"
    if lead.status == "new":
        return 4, "New lead"
    return 5, "Previous call unanswered" if lead.status == "no_answer" else "Follow-up available"


def rank(leads: list[Lead], now: datetime, *, include_all=False) -> list[Ranked]:
    earliest = datetime.min.replace(tzinfo=UTC)
    rows = []
    for lead in leads:
        group, reason = priority(lead, now)
        actionable = group < 6
        if actionable or include_all:
            key = (group, lead.follow_up_at or earliest, lead.last_contact_at or earliest, lead.id)
            fields = lead.model_dump(include=set(Lead.model_fields))
            rows.append((key, Ranked(**fields, actionable=actionable, ranking_reason=reason, read_only=lead.excluded)))
    return [row for _, row in sorted(rows, key=lambda pair: pair[0])]
