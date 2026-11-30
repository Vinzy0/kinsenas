"""US5 and US6: payroll runs.

    draft --submit--> review --approve--> approved --void--> voided
      ^                 |
      +-return-to-draft-+

Two database rules keep runs from being doubled:
- unique (business, Idempotency-Key): a retried request finds the run it already made.
- unique (business, period) among runs that aren't voided: a second live run for the same period
  is refused, whatever its key.
"""

import calendar
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Header, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from kinsenas import audit, engine
from kinsenas.auth import DbSession, Owner, now
from kinsenas.errors import ApiError
from kinsenas.models import Business, Employee, PayrollRun, Payslip, RunInput, User
from kinsenas.money import centavos
from kinsenas.rates import TABLES

router = APIRouter(prefix="/api/v1/runs")

IdempotencyKey = Annotated[str, StringConstraints(min_length=8, max_length=100)]


class RunIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    month: Annotated[str, Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")]  # "2026-11"
    cutoff: Literal[1, 2] | None = None  # semi-monthly businesses only
    pay_date: date


class InputIn(BaseModel):
    employee_id: uuid.UUID
    days_worked: Annotated[Decimal, Field(ge=0, le=31, decimal_places=2)]


class InputsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inputs: list[InputIn]


class VoidIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class PayslipOut(BaseModel):
    id: uuid.UUID
    employee_id: uuid.UUID
    full_name: str
    pay_type: str
    rate: Decimal
    days_worked: Decimal | None
    gross: Decimal
    sss: Decimal
    philhealth: Decimal
    pagibig: Decimal
    taxable: Decimal
    withholding_tax: Decimal
    net: Decimal
    rate_versions: dict[str, str]


class RunOut(BaseModel):
    id: uuid.UUID
    period_start: date
    period_end: date
    cutoff: int | None
    pay_date: date
    status: str
    approved_at: datetime | None
    voided_at: datetime | None
    void_reason: str | None
    inputs: dict[uuid.UUID, Decimal]  # employee_id -> days worked
    payslips: list[PayslipOut]


def run_out(session: Session, run: PayrollRun) -> RunOut:
    inputs = session.scalars(select(RunInput).where(RunInput.run_id == run.id))
    slips = session.scalars(
        select(Payslip).where(Payslip.run_id == run.id).order_by(Payslip.full_name)
    )
    return RunOut(
        **{k: getattr(run, k) for k in RunOut.model_fields if k not in ("inputs", "payslips")},
        inputs={i.employee_id: i.days_worked for i in inputs},
        payslips=[PayslipOut.model_validate(p, from_attributes=True) for p in slips],
    )


def get_run(session: Session, owner: User, run_id: uuid.UUID, *, lock=False) -> PayrollRun:
    query = select(PayrollRun).where(
        PayrollRun.id == run_id, PayrollRun.business_id == owner.business_id
    )
    run = session.scalar(query.with_for_update() if lock else query)
    if run is None:
        raise ApiError(404, "not_found", "payroll run not found")
    return run


def period(business: Business, body: RunIn) -> tuple[date, date]:
    year, month = map(int, body.month.split("-"))
    last = calendar.monthrange(year, month)[1]
    if business.pay_frequency == "monthly":
        if body.cutoff is not None:
            raise ApiError(422, "invalid_input", "a monthly business has no cutoffs")
        return date(year, month, 1), date(year, month, last)
    if body.cutoff is None:
        raise ApiError(422, "invalid_input", "a semi-monthly business must say cutoff 1 or 2")
    if body.cutoff == 1:
        return date(year, month, 1), date(year, month, 15)
    return date(year, month, 16), date(year, month, last)


def _transition(run: PayrollRun, allowed_from: str, to: str) -> dict:
    if run.status != allowed_from:
        raise ApiError(409, "invalid_transition", f"a {run.status} run can't become {to}")
    before = {"status": run.status}
    run.status = to
    return before


# --- routes --------------------------------------------------------------------------------


@router.get("")
def list_runs(owner: Owner, session: DbSession) -> list[RunOut]:
    runs = session.scalars(
        select(PayrollRun)
        .where(PayrollRun.business_id == owner.business_id)
        .order_by(PayrollRun.period_start.desc(), PayrollRun.created_at.desc())
    )
    return [run_out(session, r) for r in runs]


@router.post("", status_code=201)
def create_run(
    body: RunIn,
    owner: Owner,
    session: DbSession,
    response: Response,
    idempotency_key: Annotated[IdempotencyKey, Header()],
) -> RunOut:
    def existing() -> PayrollRun | None:
        return session.scalar(
            select(PayrollRun).where(
                PayrollRun.business_id == owner.business_id,
                PayrollRun.idempotency_key == idempotency_key,
            )
        )

    if run := existing():  # a retry of a request that already worked
        response.status_code = 200
        return run_out(session, run)

    business = session.get(Business, owner.business_id)
    start, end = period(business, body)
    run = PayrollRun(
        business_id=owner.business_id,
        period_start=start,
        period_end=end,
        cutoff=body.cutoff,
        pay_date=body.pay_date,
        idempotency_key=idempotency_key,
        created_by=owner.id,
    )
    session.add(run)
    try:
        session.flush()
    except IntegrityError as e:
        session.rollback()
        if getattr(e.orig.diag, "constraint_name", None) == "uq_run_idempotency_key":
            # The same key arrived twice at the same moment and the other request won.
            response.status_code = 200
            return run_out(session, existing())
        raise ApiError(409, "run_exists", "this period already has a payroll run") from None
    audit.record(session, owner, "run.create", run, after=audit.snapshot(run))
    session.commit()
    return run_out(session, run)


@router.get("/{run_id}")
def read_run(run_id: uuid.UUID, owner: Owner, session: DbSession) -> RunOut:
    return run_out(session, get_run(session, owner, run_id))


@router.put("/{run_id}/inputs")
def set_inputs(run_id: uuid.UUID, body: InputsIn, owner: Owner, session: DbSession) -> RunOut:
    run = get_run(session, owner, run_id, lock=True)
    if run.status != "draft":
        raise ApiError(409, "invalid_transition", "inputs can only change while the run is a draft")
    for item in body.inputs:
        e = session.get(Employee, item.employee_id)
        if e is None or e.business_id != owner.business_id:
            raise ApiError(404, "not_found", f"employee {item.employee_id} not found")
        if e.pay_type != "daily":
            raise ApiError(422, "invalid_input", f"{e.full_name} is monthly-rate; no days needed")
    before = {
        str(i.employee_id): str(i.days_worked)
        for i in session.scalars(select(RunInput).where(RunInput.run_id == run.id))
    }
    session.execute(delete(RunInput).where(RunInput.run_id == run.id))
    session.add_all(
        RunInput(run_id=run.id, employee_id=i.employee_id, days_worked=i.days_worked)
        for i in body.inputs
    )
    after = {str(i.employee_id): str(i.days_worked) for i in body.inputs}
    audit.record(session, owner, "run.inputs", run, before=before, after=after)
    session.commit()
    return run_out(session, run)


@router.post("/{run_id}/submit")
def submit(run_id: uuid.UUID, owner: Owner, session: DbSession) -> RunOut:
    run = get_run(session, owner, run_id, lock=True)
    before = _transition(run, "draft", "review")
    business = session.get(Business, owner.business_id)
    session.add_all(compute_payslips(session, business, run))
    audit.record(session, owner, "run.submit", run, before=before, after={"status": run.status})
    session.commit()
    return run_out(session, run)


@router.post("/{run_id}/return-to-draft")
def return_to_draft(run_id: uuid.UUID, owner: Owner, session: DbSession) -> RunOut:
    run = get_run(session, owner, run_id, lock=True)
    before = _transition(run, "review", "draft")
    session.execute(delete(Payslip).where(Payslip.run_id == run.id))  # recomputed on resubmit
    audit.record(
        session, owner, "run.return_to_draft", run, before=before, after={"status": "draft"}
    )
    session.commit()
    return run_out(session, run)


@router.post("/{run_id}/approve")
def approve(run_id: uuid.UUID, owner: Owner, session: DbSession) -> RunOut:
    run = get_run(session, owner, run_id, lock=True)
    if run.status == "approved":  # approving twice changes nothing
        return run_out(session, run)
    before = _transition(run, "review", "approved")
    run.approved_by, run.approved_at = owner.id, now()
    audit.record(session, owner, "run.approve", run, before=before, after={"status": run.status})
    session.commit()
    return run_out(session, run)


@router.post("/{run_id}/void")
def void(run_id: uuid.UUID, body: VoidIn, owner: Owner, session: DbSession) -> RunOut:
    run = get_run(session, owner, run_id, lock=True)
    # Cutoff 2's contributions were computed from cutoff 1's pay, so it must go first.
    if run.cutoff == 1 and _other_cutoff(session, run, 2, ("draft", "review", "approved")):
        raise ApiError(409, "cutoff_2_depends", "void or delete this month's cutoff 2 first")
    before = _transition(run, "approved", "voided")
    run.voided_by, run.voided_at, run.void_reason = owner.id, now(), body.reason
    after = {"status": run.status, "reason": body.reason}
    audit.record(session, owner, "run.void", run, before=before, after=after)
    session.commit()
    return run_out(session, run)


# --- the calculation -----------------------------------------------------------------------


def _month_bounds(d: date) -> tuple[date, date]:
    return d.replace(day=1), d.replace(day=calendar.monthrange(d.year, d.month)[1])


def _other_cutoff(
    session: Session, run: PayrollRun, cutoff: int, statuses: tuple[str, ...]
) -> PayrollRun | None:
    """This month's run for the other cutoff, if one exists in one of these statuses."""
    first, last = _month_bounds(run.period_start)
    return session.scalar(
        select(PayrollRun).where(
            PayrollRun.business_id == run.business_id,
            PayrollRun.cutoff == cutoff,
            PayrollRun.period_start.between(first, last),
            PayrollRun.status.in_(statuses),
        )
    )


def compute_payslips(session: Session, business: Business, run: PayrollRun) -> list[Payslip]:
    employees = session.scalars(
        select(Employee).where(
            Employee.business_id == business.id,
            Employee.is_active,
            Employee.hired_on <= run.period_end,
        )
    ).all()
    days = {
        i.employee_id: i.days_worked
        for i in session.scalars(select(RunInput).where(RunInput.run_id == run.id))
    }
    missing = [e.full_name for e in employees if e.pay_type == "daily" and e.id not in days]
    if missing:
        raise ApiError(422, "missing_days", "enter days worked for: " + ", ".join(missing))

    # Semi-monthly: all of the month's contributions come out in cutoff 2, on the month's total.
    earlier_gross: dict[uuid.UUID, Decimal] = {}
    if run.cutoff == 2:
        first = _other_cutoff(session, run, 1, ("approved",))
        if first is None:
            raise ApiError(409, "cutoff_1_not_approved", "approve this month's cutoff 1 first")
        earlier_gross = {
            p.employee_id: p.gross
            for p in session.scalars(select(Payslip).where(Payslip.run_id == first.id))
        }

    slips = []
    for e in employees:
        if e.pay_type == "daily":
            gross = centavos(e.rate * days[e.id])
        elif run.cutoff is None:
            gross = e.rate
        elif run.cutoff == 1:
            gross = centavos(e.rate / 2)
        else:  # cutoff 2 gets the rest, so the two halves always add up to the monthly rate
            gross = e.rate - centavos(e.rate / 2)
        basis = None
        if run.cutoff != 1:
            basis = engine.Basis(
                month=run.period_start.replace(day=1),
                month_gross=earlier_gross.get(e.id, Decimal(0)) + gross,
                philhealth_salary=engine.philhealth_salary(e.pay_type, e.rate, e.emr_days),
            )
        try:
            p = engine.payslip(
                TABLES,
                pay_date=run.pay_date,
                frequency=business.pay_frequency,
                gross=gross,
                basis=basis,
                is_mwe=e.is_mwe,
            )
        except engine.NegativeNetPay as err:
            raise ApiError(422, "negative_net_pay", f"{e.full_name}: {err}") from None
        slips.append(
            Payslip(
                run_id=run.id,
                employee_id=e.id,
                full_name=e.full_name,
                pay_type=e.pay_type,
                rate=e.rate,
                days_worked=days.get(e.id),
                **vars(p),
            )
        )
    return slips
