from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from kinsenas.rates import NoRateTable, load_file, load_tables, table_in_effect

TABLES = load_tables()


def test_every_real_table_loads():
    assert all(TABLES[agency] for agency in ("sss", "philhealth", "pagibig", "bir"))


def test_numbers_are_exact_decimals_not_floats():
    ph = table_in_effect(TABLES, "philhealth", date(2026, 11, 1))
    assert ph.premium_rate == Decimal("0.05")
    assert type(ph.premium_rate) is Decimal
    bir = table_in_effect(TABLES, "bir", date(2026, 11, 30))
    assert bir.tables["monthly"][3].base_tax == Decimal("8541.80")


@pytest.mark.parametrize(
    ("on", "expected"),
    [
        (date(2018, 1, 1), date(2018, 1, 1)),
        (date(2022, 12, 31), date(2018, 1, 1)),  # last day of Annex D
        (date(2023, 1, 1), date(2023, 1, 1)),  # first day of Annex E
        (date(2026, 11, 30), date(2023, 1, 1)),
    ],
)
def test_picks_newest_table_on_or_before_the_date(on, expected):
    assert table_in_effect(TABLES, "bir", on).effective == expected


def test_no_table_before_the_first_one():
    with pytest.raises(NoRateTable, match="sss"):
        table_in_effect(TABLES, "sss", date(2024, 12, 31))


def test_unknown_agency_is_a_clear_error():
    # Asking for an agency with no tables must not crash with KeyError.
    with pytest.raises(NoRateTable, match="gsis"):
        table_in_effect(TABLES, "gsis", date(2026, 11, 30))


def test_pagibig_table_starts_february_2024():
    with pytest.raises(NoRateTable):
        table_in_effect(TABLES, "pagibig", date(2024, 1, 1))
    t = table_in_effect(TABLES, "pagibig", date(2024, 2, 1))
    assert (t.rate, t.max_fund_salary) == (Decimal("0.02"), Decimal("10000.00"))


def test_missing_rates_folder_fails_at_load(tmp_path):
    # e.g. the app installed without the rates/ folder and KINSENAS_RATES_DIR unset
    with pytest.raises(FileNotFoundError, match="KINSENAS_RATES_DIR"):
        load_tables(tmp_path)


GOOD_BIR = """\
agency: bir
effective: 2030-01-01
applies_by: pay_date
source: test
tables:
  monthly:
    - {over: 0, base_tax: 0, rate: 0}
    - {over: 100, base_tax: 0, rate: 0.10}
"""


@pytest.mark.parametrize(
    ("broken", "error"),
    [
        (GOOD_BIR.replace("over: 100", "over: 0"), "ascending"),
        (GOOD_BIR.replace("over: 0,", "over: 5,"), "start at 0"),
        (GOOD_BIR.replace("rate: 0.10", "rate: 1.5"), "less than or equal to 1"),
        (GOOD_BIR.replace("source: test", "source: test\nsurprise: 1"), "Extra inputs"),
        (GOOD_BIR.replace("pay_date", "whenever"), "applies_by"),
    ],
)
def test_malformed_files_are_rejected(tmp_path, broken, error):
    path = tmp_path / "bir" / "2030-01-01.yaml"
    path.parent.mkdir()
    path.write_text(GOOD_BIR, encoding="utf-8")
    load_file(path)  # the unbroken version is valid

    path.write_text(broken, encoding="utf-8")
    with pytest.raises(ValidationError, match=error):
        load_file(path)


def test_file_name_must_match_effective_date(tmp_path):
    path = tmp_path / "bir" / "2031-01-01.yaml"
    path.parent.mkdir()
    path.write_text(GOOD_BIR, encoding="utf-8")
    with pytest.raises(ValueError, match="file name must match"):
        load_file(path)


# Transcription checks: catch typos in the YAML by testing patterns the official tables follow.


def test_sss_rows_follow_the_circular_pattern():
    rows = table_in_effect(TABLES, "sss", date(2026, 1, 1)).brackets
    assert len(rows) == 61
    msc = [r.msc_regular_ss + r.msc_mpf for r in rows]
    assert msc[0] == 5000 and msc[-1] == 35000
    assert all(b - a == 500 for a, b in zip(msc, msc[1:], strict=False))
    # The employee share is the same fraction of the salary credit on every row.
    shares = {(r.employee_regular_ss + r.employee_mpf) / m for r, m in zip(rows, msc, strict=True)}
    assert len(shares) == 1


@pytest.mark.parametrize("frequency", ["monthly", "semi_monthly"])
def test_bir_annex_e_has_no_jumps_between_brackets(frequency):
    # In Annex E each bracket's base tax equals the previous bracket's tax at that point.
    # (Annex D does not have this property, so it is not checked.)
    brackets = table_in_effect(TABLES, "bir", date(2023, 1, 1)).tables[frequency]
    for prev, nxt in zip(brackets, brackets[1:], strict=False):
        assert prev.base_tax + prev.rate * (nxt.over - prev.over) == nxt.base_tax
