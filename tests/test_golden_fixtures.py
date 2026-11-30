"""Phase 1 only checks the golden files are well-formed. Phase 2 runs the engine against them."""

from datetime import date
from pathlib import Path

import pytest

from kinsenas.rates import load_tables, read_yaml, table_in_effect

GOLDEN = Path(__file__).parent / "golden"
TABLES = load_tables()


@pytest.mark.parametrize("path", sorted(GOLDEN.glob("*.yaml")), ids=lambda p: p.stem)
def test_golden_file_is_well_formed(path):
    cases = read_yaml(path)["cases"]
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)), "duplicate case id"
    for case in cases:
        assert case["kind"] in {"official_example", "table_value", "rule_derived"}
        assert case["source"]
        assert any(key.startswith("expected_") for key in case)
        # Every case falls on a date that has a rate table, so Phase 2 can actually run it.
        on = case.get("pay_date") or case["contribution_month"]
        assert isinstance(on, date)
        table_in_effect(TABLES, path.stem, on)
