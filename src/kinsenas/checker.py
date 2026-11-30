"""US1: the public take-home checker. One month, monthly tax table, nothing stored."""

from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, model_validator

from kinsenas import engine
from kinsenas.money import centavos
from kinsenas.rates import load_tables

router = APIRouter(prefix="/api/v1/checker")
TABLES = load_tables()  # at import, so a broken rate file stops the app from starting
MANILA = timezone(timedelta(hours=8))  # the Philippines has no daylight saving time

Peso = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


def today_in_manila() -> date:
    return datetime.now(UTC).astimezone(MANILA).date()


class TakeHomeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    monthly_salary: Peso | None = None
    daily_rate: Peso | None = None
    days_worked: Annotated[Decimal, Field(ge=0, le=31, decimal_places=2)] | None = None
    emr_days: engine.EmrDays = 313
    on: date | None = None
    is_mwe: bool = False

    @model_validator(mode="after")
    def _one_way_of_paying(self):
        monthly = self.monthly_salary is not None
        daily = self.daily_rate is not None or self.days_worked is not None
        if monthly == daily:
            raise ValueError("give either monthly_salary, or daily_rate and days_worked")
        if daily and (self.daily_rate is None or self.days_worked is None):
            raise ValueError("daily pay needs both daily_rate and days_worked")
        return self


class TakeHomeOut(BaseModel):
    gross: Decimal
    sss: Decimal
    philhealth: Decimal
    pagibig: Decimal
    taxable: Decimal
    withholding_tax: Decimal
    net: Decimal
    rate_versions: dict[str, str]


@router.post("/take-home")
def take_home(body: TakeHomeIn) -> TakeHomeOut:
    on = body.on or today_in_manila()
    if body.monthly_salary is not None:
        gross = body.monthly_salary
        ph_salary = engine.philhealth_salary("monthly", gross, None)
    else:
        gross = centavos(body.daily_rate * body.days_worked)
        ph_salary = engine.philhealth_salary("daily", body.daily_rate, body.emr_days)
    basis = engine.Basis(month=on.replace(day=1), month_gross=gross, philhealth_salary=ph_salary)
    p = engine.payslip(
        TABLES, pay_date=on, frequency="monthly", gross=gross, basis=basis, is_mwe=body.is_mwe
    )
    return TakeHomeOut(**vars(p))
