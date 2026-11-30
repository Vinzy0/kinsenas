"""Phase 2: the engine must reproduce every golden case exactly."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from kinsenas import engine
from kinsenas.rates import load_tables, read_yaml

GOLDEN = Path(__file__).parent / "golden"
TABLES = load_tables()


def cases(agency):
    return pytest.mark.parametrize(
        "case", read_yaml(GOLDEN / f"{agency}.yaml")["cases"], ids=lambda c: c["id"]
    )


@cases("sss")
def test_sss(case):
    got = engine.sss(TABLES, case["contribution_month"], case["monthly_compensation"])
    assert got == case["expected_employee"]


@cases("philhealth")
def test_philhealth(case):
    # The golden figure is the whole premium; the employee pays half (circular V.B).
    got = engine.philhealth(TABLES, case["contribution_month"], case["monthly_basic_salary"])
    assert got == case["expected_premium"] / 2


@cases("pagibig")
def test_pagibig(case):
    got = engine.pagibig(TABLES, case["contribution_month"], case["monthly_fund_salary"])
    assert got == case["expected_employee"]


@cases("bir")
def test_withholding_tax(case):
    got = engine.withholding_tax(
        TABLES, case["pay_date"], case["frequency"], case["taxable_compensation"]
    )
    assert got == case["expected_tax"]


def test_amounts_are_whole_centavos():
    got = engine.philhealth(TABLES, date(2026, 1, 1), Decimal("25123.45"))
    # 5% of 25,123.45 = 1,256.1725; half = 628.08625, rounded half-up = 628.09
    assert got == Decimal("628.09")
    assert got.as_tuple().exponent == -2
