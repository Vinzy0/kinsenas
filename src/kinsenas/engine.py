"""Payroll math: employee contributions, withholding tax and net pay.

Pure functions. Every number comes from a rate table in rates/, picked by date.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from kinsenas.money import centavos
from kinsenas.rates import table_in_effect

Frequency = Literal["monthly", "semi_monthly"]
PayType = Literal["monthly", "daily"]
# DOLE Handbook 2024, section E: days per year used to turn a daily rate into a monthly rate.
EmrDays = Literal[395, 313, 305, 261, 253]


class NegativeNetPay(ValueError):
    """Deductions would exceed gross pay. Refused, never clamped to zero."""


def sss(tables, month: date, compensation: Decimal) -> Decimal:
    """Employee share (regular SS + MPF) from the bracket the compensation falls in."""
    table = table_in_effect(tables, "sss", month)
    row = [b for b in table.brackets if b.compensation_from <= compensation][-1]
    return centavos(row.employee_regular_ss + row.employee_mpf)


def philhealth(tables, month: date, basic_salary: Decimal) -> Decimal:
    """Employee half of the premium. Salary is clamped to the floor and ceiling (circular V.C)."""
    t = table_in_effect(tables, "philhealth", month)
    salary = min(max(basic_salary, t.income_floor), t.income_ceiling)
    return centavos(salary * t.premium_rate * t.employee_share)


def pagibig(tables, month: date, fund_salary: Decimal) -> Decimal:
    t = table_in_effect(tables, "pagibig", month)
    rate = t.low_salary_rate if fund_salary <= t.low_salary_max else t.rate
    return centavos(min(fund_salary, t.max_fund_salary) * rate)


def withholding_tax(tables, pay_date: date, frequency: Frequency, taxable: Decimal) -> Decimal:
    """base_tax + rate x (taxable - over), using the highest bracket whose floor is reached."""
    brackets = table_in_effect(tables, "bir", pay_date).tables[frequency]
    taxable = max(taxable, Decimal(0))
    b = [b for b in brackets if b.over <= taxable][-1]
    return centavos(b.base_tax + b.rate * (taxable - b.over))


def philhealth_salary(pay_type: PayType, rate: Decimal, emr_days: int | None) -> Decimal:
    """Monthly basic salary for PhilHealth. Daily-paid: DOLE EEMR = daily rate x days / 12."""
    return rate if pay_type == "monthly" else rate * emr_days / 12


@dataclass(frozen=True)
class Basis:
    """What the month's contributions are computed on."""

    month: date  # first day of the contribution month
    month_gross: Decimal  # SSS compensation and Pag-IBIG fund salary
    philhealth_salary: Decimal


@dataclass(frozen=True)
class Payslip:
    gross: Decimal
    sss: Decimal
    philhealth: Decimal
    pagibig: Decimal
    taxable: Decimal
    withholding_tax: Decimal
    net: Decimal
    rate_versions: dict[str, str]  # agency -> effective date of the table used


def payslip(
    tables,
    *,
    pay_date: date,
    frequency: Frequency,
    gross: Decimal,
    basis: Basis | None,
    is_mwe: bool = False,
) -> Payslip:
    """One period's pay. basis=None means no contributions this period (semi-monthly cutoff 1)."""
    zero = Decimal("0.00")
    versions = {}
    s = ph = pi = zero
    if basis is not None:
        s = sss(tables, basis.month, basis.month_gross)
        ph = philhealth(tables, basis.month, basis.philhealth_salary)
        pi = pagibig(tables, basis.month, basis.month_gross)
        for agency in ("sss", "philhealth", "pagibig"):
            versions[agency] = table_in_effect(tables, agency, basis.month).effective.isoformat()
    taxable = gross - s - ph - pi
    # RR 11-2018: minimum wage earners' statutory minimum wage is exempt.
    tax = zero if is_mwe else withholding_tax(tables, pay_date, frequency, taxable)
    versions["bir"] = table_in_effect(tables, "bir", pay_date).effective.isoformat()
    net = taxable - tax
    if net < 0:
        raise NegativeNetPay(f"deductions {gross - net} exceed gross pay {gross}")
    return Payslip(gross, s, ph, pi, taxable, tax, net, versions)
