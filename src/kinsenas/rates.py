"""Load the versioned rate tables in rates/ and pick the one in effect on a date.

No calculation happens here. This module only reads, validates and selects data.
"""

import os
from datetime import date
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

RATES_DIR = Path(os.environ.get("KINSENAS_RATES_DIR", Path(__file__).parents[2] / "rates"))


class _DecimalLoader(yaml.SafeLoader):
    """A YAML loader that reads 0.05 as Decimal("0.05"), never as a float."""


_DecimalLoader.add_constructor(
    "tag:yaml.org,2002:float",
    lambda loader, node: Decimal(loader.construct_scalar(node)),
)


class _Table(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    agency: str
    effective: date
    # Which date picks the table: pay date (BIR) or contribution month (SSS, PhilHealth).
    applies_by: Literal["pay_date", "contribution_month"]
    source: str


Rate = Annotated[Decimal, Field(ge=0, le=1)]
Money = Annotated[Decimal, Field(ge=0)]


class SssBracket(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    compensation_from: Money
    msc_regular_ss: Money
    msc_mpf: Money
    employee_regular_ss: Money
    employee_mpf: Money


class SssTable(_Table):
    agency: Literal["sss"]
    brackets: list[SssBracket]

    @model_validator(mode="after")
    def _brackets_start_at_zero_and_ascend(self):
        _check_ascending([b.compensation_from for b in self.brackets], "compensation_from")
        return self


class PhilHealthTable(_Table):
    agency: Literal["philhealth"]
    premium_rate: Rate
    income_floor: Money
    income_ceiling: Money
    employee_share: Rate

    @model_validator(mode="after")
    def _floor_below_ceiling(self):
        if self.income_floor >= self.income_ceiling:
            raise ValueError("income_floor must be below income_ceiling")
        return self


class PagibigTable(_Table):
    agency: Literal["pagibig"]
    low_salary_max: Money  # at or below this, low_salary_rate applies
    low_salary_rate: Rate
    rate: Rate
    max_fund_salary: Money

    @model_validator(mode="after")
    def _low_tier_below_cap(self):
        if self.low_salary_max >= self.max_fund_salary:
            raise ValueError("low_salary_max must be below max_fund_salary")
        return self


class BirBracket(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    over: Money
    base_tax: Money
    rate: Rate


class BirTable(_Table):
    agency: Literal["bir"]
    tables: dict[Literal["monthly", "semi_monthly"], list[BirBracket]]

    @model_validator(mode="after")
    def _brackets_start_at_zero_and_ascend(self):
        for frequency, brackets in self.tables.items():
            _check_ascending([b.over for b in brackets], f"{frequency}.over")
        return self


def _check_ascending(values: list[Decimal], name: str) -> None:
    if not values or values[0] != 0:
        raise ValueError(f"{name}: the first bracket must start at 0")
    if any(a >= b for a, b in pairwise(values)):
        raise ValueError(f"{name}: brackets must be strictly ascending")


SCHEMAS: dict[str, type[_Table]] = {
    "sss": SssTable,
    "philhealth": PhilHealthTable,
    "pagibig": PagibigTable,
    "bir": BirTable,
}


class NoRateTable(LookupError):
    """No table for this agency is in effect on the requested date."""


def read_yaml(path: Path):
    return yaml.load(path.read_text(encoding="utf-8"), Loader=_DecimalLoader)  # noqa: S506 (SafeLoader subclass)


def load_file(path: Path) -> _Table:
    table = SCHEMAS[path.parent.name].model_validate(read_yaml(path))
    if table.effective.isoformat() != path.stem:
        raise ValueError(f"{path}: file name must match its effective date {table.effective}")
    return table


def load_tables(rates_dir: Path = RATES_DIR) -> dict[str, list[_Table]]:
    """Every table per agency, oldest first. A bad or missing file fails here, not on payday."""
    tables = {}
    for agency in SCHEMAS:
        files = list((rates_dir / agency).glob("*.yaml"))
        if not files:  # glob on a missing folder returns nothing instead of failing
            raise FileNotFoundError(
                f"no {agency} rate files in {rates_dir}; set KINSENAS_RATES_DIR"
            )
        tables[agency] = sorted((load_file(p) for p in files), key=lambda t: t.effective)
    return tables


def table_in_effect(tables: dict[str, list[_Table]], agency: str, on: date) -> _Table:
    """The newest table whose effective date is on or before `on`."""
    in_effect = [t for t in tables.get(agency, []) if t.effective <= on]
    if not in_effect:
        raise NoRateTable(f"no {agency} rate table in effect on {on.isoformat()}")
    return in_effect[-1]


# Loaded once at import, so a broken rate file stops the app from starting.
TABLES = load_tables()
