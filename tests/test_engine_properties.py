"""Properties that must hold for any pay, not just the golden cases."""

from datetime import date
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from kinsenas import engine
from kinsenas.rates import load_tables

TABLES = load_tables()
CENTAVO = Decimal("0.01")

pesos = st.decimals(min_value=CENTAVO, max_value=Decimal("2000000"), places=2)
months = st.dates(min_value=date(2025, 1, 1), max_value=date(2027, 12, 1)).map(
    lambda d: d.replace(day=1)
)


@given(gross=pesos, month=months, is_mwe=st.booleans())
def test_monthly_payslip_invariants(gross, month, is_mwe):
    basis = engine.Basis(month=month, month_gross=gross, philhealth_salary=gross)
    try:
        p = engine.payslip(
            TABLES, pay_date=month, frequency="monthly", gross=gross, basis=basis, is_mwe=is_mwe
        )
    except engine.NegativeNetPay:
        return  # only possible for tiny salaries below the contribution floors
    deductions = [p.sss, p.philhealth, p.pagibig, p.withholding_tax]
    assert all(d >= 0 for d in deductions)
    assert p.net == gross - sum(deductions)
    assert 0 <= p.net <= gross
    assert all(x == x.quantize(CENTAVO) for x in [*deductions, p.net, p.taxable])
    assert p.taxable == gross - p.sss - p.philhealth - p.pagibig
    if is_mwe:
        assert p.withholding_tax == 0


@given(salary=pesos, month=months)
def test_contributions_never_exceed_their_ceilings(salary, month):
    assert engine.sss(TABLES, month, salary) <= Decimal("1750.00")
    assert engine.philhealth(TABLES, month, salary) <= Decimal("2500.00")
    assert engine.pagibig(TABLES, month, salary) <= Decimal("200.00")


@given(a=pesos, b=pesos, month=months)
def test_more_pay_never_means_less_contribution(a, b, month):
    lo, hi = sorted([a, b])
    for fn in (engine.sss, engine.philhealth, engine.pagibig):
        assert fn(TABLES, month, lo) <= fn(TABLES, month, hi)


@given(a=pesos, b=pesos)
def test_more_taxable_pay_never_means_less_tax(a, b):
    lo, hi = sorted([a, b])
    for freq in ("monthly", "semi_monthly"):
        on = date(2026, 11, 30)
        assert engine.withholding_tax(TABLES, on, freq, lo) <= engine.withholding_tax(
            TABLES, on, freq, hi
        )


def test_cutoff_one_has_no_contributions():
    p = engine.payslip(
        TABLES,
        pay_date=date(2026, 11, 15),
        frequency="semi_monthly",
        gross=Decimal("15000.00"),
        basis=None,
    )
    assert (p.sss, p.philhealth, p.pagibig) == (0, 0, 0)
    assert p.rate_versions == {"bir": "2023-01-01"}


def test_negative_net_is_refused_not_clamped():
    # Cutoff 2 pays a tiny amount, but the month's contributions are based on a large total.
    basis = engine.Basis(
        month=date(2026, 11, 1), month_gross=Decimal("30000"), philhealth_salary=Decimal("30000")
    )
    try:
        engine.payslip(
            TABLES,
            pay_date=date(2026, 11, 30),
            frequency="semi_monthly",
            gross=Decimal("100.00"),
            basis=basis,
        )
    except engine.NegativeNetPay as e:
        assert "100.00" in str(e)
    else:
        raise AssertionError("expected NegativeNetPay")


def test_daily_rate_philhealth_uses_dole_equivalent_monthly_rate():
    # 600/day x 313 / 12 = 15,650 basic salary; 5% = 782.50; employee half = 391.25
    assert engine.philhealth_salary("daily", Decimal("600"), 313) == Decimal("15650")
    assert engine.philhealth(TABLES, date(2026, 11, 1), Decimal("15650")) == Decimal("391.25")


def test_monthly_rate_philhealth_uses_the_monthly_rate():
    assert engine.philhealth_salary("monthly", Decimal("25000"), None) == Decimal("25000")
