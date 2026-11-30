"""US3 and US4: the owner manages employees and invites them to log in."""

import secrets
import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from kinsenas import audit
from kinsenas.auth import (
    Credentials,
    DbSession,
    Owner,
    TokenOut,
    hash_password,
    limit_auth,
    log_in,
    now,
    sha256,
)
from kinsenas.engine import EmrDays
from kinsenas.errors import ApiError
from kinsenas.models import Employee, Invite, User

router = APIRouter(prefix="/api/v1")
INVITE_TTL = timedelta(days=7)
DEFAULT_EMR_DAYS = 313  # DOLE factor for a 6-day week, the common case

Peso = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]
Name = Annotated[str, Field(min_length=1, max_length=200)]


class EmployeeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: Name
    pay_type: Literal["monthly", "daily"]
    rate: Peso
    emr_days: EmrDays | None = None
    is_mwe: bool = False
    hired_on: date
    is_active: bool = True

    @model_validator(mode="after")
    def _emr_days_for_daily_only(self):
        if self.pay_type == "monthly" and self.emr_days is not None:
            raise ValueError("emr_days is only for daily-rate employees")
        if self.pay_type == "daily" and self.emr_days is None:
            self.emr_days = DEFAULT_EMR_DAYS
        return self


class EmployeePatch(BaseModel):
    """Pay type can't change: past payslips and the DOLE factor depend on it."""

    model_config = ConfigDict(extra="forbid")

    full_name: Name | None = None
    rate: Peso | None = None
    emr_days: EmrDays | None = None
    is_mwe: bool | None = None
    hired_on: date | None = None
    is_active: bool | None = None


class EmployeeOut(BaseModel):
    id: uuid.UUID
    full_name: str
    pay_type: str
    rate: Decimal
    emr_days: int | None
    is_mwe: bool
    hired_on: date
    is_active: bool
    has_account: bool


def employee_out(session: Session, e: Employee) -> EmployeeOut:
    has_account = session.scalar(select(User.id).where(User.employee_id == e.id)) is not None
    fields = {k: getattr(e, k) for k in EmployeeOut.model_fields if k != "has_account"}
    return EmployeeOut(**fields, has_account=has_account)


def get_employee(session: Session, owner: User, employee_id: uuid.UUID) -> Employee:
    """Another business's employee is reported as not found, so IDs can't be probed."""
    e = session.get(Employee, employee_id)
    if e is None or e.business_id != owner.business_id:
        raise ApiError(404, "not_found", "employee not found")
    return e


@router.get("/employees")
def list_employees(owner: Owner, session: DbSession) -> list[EmployeeOut]:
    rows = session.scalars(
        select(Employee)
        .where(Employee.business_id == owner.business_id)
        .order_by(Employee.full_name)
    )
    return [employee_out(session, e) for e in rows]


@router.post("/employees", status_code=201)
def create_employee(body: EmployeeIn, owner: Owner, session: DbSession) -> EmployeeOut:
    e = Employee(business_id=owner.business_id, **body.model_dump())
    session.add(e)
    session.flush()
    audit.record(session, owner, "employee.create", e, after=audit.snapshot(e))
    session.commit()
    return employee_out(session, e)


@router.get("/employees/{employee_id}")
def read_employee(employee_id: uuid.UUID, owner: Owner, session: DbSession) -> EmployeeOut:
    return employee_out(session, get_employee(session, owner, employee_id))


@router.patch("/employees/{employee_id}")
def update_employee(
    employee_id: uuid.UUID, body: EmployeePatch, owner: Owner, session: DbSession
) -> EmployeeOut:
    e = get_employee(session, owner, employee_id)
    changes = body.model_dump(exclude_unset=True)
    if any(v is None for v in changes.values()):
        raise ApiError(422, "invalid_input", "fields cannot be set to null")
    if "emr_days" in changes and e.pay_type == "monthly":
        raise ApiError(422, "invalid_input", "emr_days is only for daily-rate employees")
    before = audit.snapshot(e)
    for k, v in changes.items():
        setattr(e, k, v)
    session.flush()
    audit.record(session, owner, "employee.update", e, before=before, after=audit.snapshot(e))
    session.commit()
    return employee_out(session, e)


# --- invites -------------------------------------------------------------------------------


class InviteOut(BaseModel):
    token: str  # shown once; only its hash is stored
    path: str  # the web app page that accepts it
    expires_at: datetime


@router.post("/employees/{employee_id}/invite", status_code=201)
def invite_employee(employee_id: uuid.UUID, owner: Owner, session: DbSession) -> InviteOut:
    e = get_employee(session, owner, employee_id)
    if session.scalar(select(User.id).where(User.employee_id == e.id)):
        raise ApiError(409, "already_joined", "this employee already has an account")
    raw = secrets.token_urlsafe(32)
    invite = Invite(employee_id=e.id, token_hash=sha256(raw), expires_at=now() + INVITE_TTL)
    session.add(invite)
    session.flush()
    audit.record(session, owner, "invite.create", invite, after={"employee_id": str(e.id)})
    session.commit()
    return InviteOut(token=raw, path=f"/invite/{raw}", expires_at=invite.expires_at)


@router.post("/invites/{token}/accept", status_code=201, dependencies=[Depends(limit_auth)])
def accept_invite(
    token: str, body: Credentials, session: DbSession, response: Response
) -> TokenOut:
    invite = session.scalar(
        select(Invite).where(Invite.token_hash == sha256(token)).with_for_update()
    )
    if invite is None:
        raise ApiError(404, "not_found", "invite not found")
    if invite.used_at is not None or invite.expires_at <= now():
        raise ApiError(410, "invite_gone", "this invite was already used or has expired")
    employee = session.get(Employee, invite.employee_id)
    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        role="employee",
        business_id=employee.business_id,
        employee_id=employee.id,
    )
    session.add(user)
    invite.used_at = now()
    try:
        session.flush()
    except IntegrityError:  # email taken, or the employee joined through another invite
        session.rollback()
        raise ApiError(
            409, "email_taken", "this email or employee already has an account"
        ) from None
    audit.record(session, user, "invite.accept", invite, after={"user_id": str(user.id)})
    return log_in(session, response, user)
