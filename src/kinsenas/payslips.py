"""US7: an employee sees their own payslips from approved runs, and nothing else."""

import uuid
from datetime import date

from fastapi import APIRouter
from sqlalchemy import select

from kinsenas.auth import DbSession, Employee
from kinsenas.errors import ApiError
from kinsenas.models import PayrollRun, Payslip
from kinsenas.runs import PayslipOut

router = APIRouter(prefix="/api/v1/me/payslips")


class MyPayslipOut(PayslipOut):
    period_start: date
    period_end: date
    pay_date: date


def _mine(user):
    return (
        select(Payslip, PayrollRun)
        .join(PayrollRun, Payslip.run_id == PayrollRun.id)
        .where(Payslip.employee_id == user.employee_id, PayrollRun.status == "approved")
    )


def _out(slip: Payslip, run: PayrollRun) -> MyPayslipOut:
    return MyPayslipOut(
        **PayslipOut.model_validate(slip, from_attributes=True).model_dump(),
        period_start=run.period_start,
        period_end=run.period_end,
        pay_date=run.pay_date,
    )


@router.get("")
def my_payslips(user: Employee, session: DbSession) -> list[MyPayslipOut]:
    rows = session.execute(_mine(user).order_by(PayrollRun.pay_date.desc()))
    return [_out(slip, run) for slip, run in rows]


@router.get("/{payslip_id}")
def my_payslip(payslip_id: uuid.UUID, user: Employee, session: DbSession) -> MyPayslipOut:
    row = session.execute(_mine(user).where(Payslip.id == payslip_id)).first()
    if row is None:  # someone else's payslip looks exactly like a missing one
        raise ApiError(404, "not_found", "payslip not found")
    return _out(*row)
