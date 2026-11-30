from concurrent.futures import ThreadPoolExecutor

import pytest
from conftest import add_employee, signup_owner
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from kinsenas.db import SessionLocal, engine
from kinsenas.main import app
from kinsenas.models import AuditLog, PayrollRun

NOV = {"month": "2026-11", "pay_date": "2026-11-30"}


def code(r):
    return r.json()["error"]["code"]


def create_run(api, owner, key="key-nov-2026", **body):
    return api.post("/api/v1/runs", json=NOV | body, headers=owner | {"Idempotency-Key": key})


def act(api, owner, run_id, action, **body):
    return api.post(f"/api/v1/runs/{run_id}/{action}", json=body or None, headers=owner)


def slips_by_name(run):
    return {p["full_name"]: p for p in run["payslips"]}


@pytest.fixture
def monthly(api):
    """A monthly business with one monthly-rate and one daily-rate employee."""
    owner = signup_owner(api)
    juan = add_employee(api, owner)
    ana = add_employee(api, owner, full_name="Ana Reyes", pay_type="daily", rate="600.00")
    return owner, juan, ana


def test_full_monthly_run(api, monthly):
    owner, juan, ana = monthly
    run = create_run(api, owner).json()
    assert run["status"] == "draft"
    assert (run["period_start"], run["period_end"]) == ("2026-11-01", "2026-11-30")

    r = act(api, owner, run["id"], "submit")
    assert r.status_code == 422
    assert code(r) == "missing_days"
    assert "Ana Reyes" in r.json()["error"]["message"]

    inputs = {"inputs": [{"employee_id": ana["id"], "days_worked": "22"}]}
    assert (
        api.put(f"/api/v1/runs/{run['id']}/inputs", json=inputs, headers=owner).status_code == 200
    )

    run = act(api, owner, run["id"], "submit").json()
    assert run["status"] == "review"
    slips = slips_by_name(run)
    assert slips["Juan dela Cruz"]["net"] == "22611.20"  # same as the checker for 25,000
    assert slips["Ana Reyes"]["gross"] == "13200.00"
    assert slips["Ana Reyes"]["philhealth"] == "391.25"  # DOLE: 600 x 313 / 12
    assert slips["Ana Reyes"]["days_worked"] == "22.00"
    assert slips["Juan dela Cruz"]["rate_versions"]["bir"] == "2023-01-01"

    run = act(api, owner, run["id"], "approve").json()
    assert run["status"] == "approved"
    assert run["approved_at"]


def test_same_idempotency_key_returns_the_same_run(api, monthly):
    owner, *_ = monthly
    first = create_run(api, owner)
    again = create_run(api, owner)
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json()["id"] == again.json()["id"]


def test_second_live_run_for_the_period_is_409_even_with_a_new_key(api, monthly):
    owner, *_ = monthly
    create_run(api, owner)
    r = create_run(api, owner, key="another-key-123")
    assert r.status_code == 409
    assert code(r) == "run_exists"


def test_idempotency_key_is_required(api, monthly):
    owner, *_ = monthly
    assert api.post("/api/v1/runs", json=NOV, headers=owner).status_code == 422


def parallel(n, fn):
    with ThreadPoolExecutor(n) as pool:
        return list(pool.map(fn, range(n)))


def test_duplicate_requests_at_the_same_moment_make_one_run(api, monthly):
    owner, *_ = monthly

    def same_key(_):
        with TestClient(app) as c:
            return create_run(c, owner, key="same-key-at-once")

    responses = parallel(8, same_key)
    assert {r.status_code for r in responses} <= {200, 201}
    assert len({r.json()["id"] for r in responses}) == 1
    with SessionLocal() as s:
        assert s.scalar(select(func.count()).select_from(PayrollRun)) == 1


def test_different_keys_at_the_same_moment_still_make_one_run(api, monthly):
    owner, *_ = monthly

    def new_key(i):
        with TestClient(app) as c:
            return create_run(c, owner, key=f"racing-key-{i}")

    codes = sorted(r.status_code for r in parallel(8, new_key))
    assert codes == [201] + [409] * 7


def test_invalid_transitions_are_409(api, monthly):
    owner, juan, ana = monthly
    run_id = create_run(api, owner).json()["id"]
    assert act(api, owner, run_id, "approve").status_code == 409
    assert act(api, owner, run_id, "return-to-draft").status_code == 409
    assert act(api, owner, run_id, "void", reason="mistake").status_code == 409
    inputs = {"inputs": [{"employee_id": ana["id"], "days_worked": "20"}]}
    api.put(f"/api/v1/runs/{run_id}/inputs", json=inputs, headers=owner)
    act(api, owner, run_id, "submit")
    assert act(api, owner, run_id, "submit").status_code == 409
    assert api.put(f"/api/v1/runs/{run_id}/inputs", json=inputs, headers=owner).status_code == 409


def test_approving_twice_changes_nothing(api, monthly):
    owner, juan, ana = monthly
    run_id = create_run(api, owner).json()["id"]
    api.put(
        f"/api/v1/runs/{run_id}/inputs",
        json={"inputs": [{"employee_id": ana["id"], "days_worked": "20"}]},
        headers=owner,
    )
    act(api, owner, run_id, "submit")
    first = act(api, owner, run_id, "approve").json()
    second = act(api, owner, run_id, "approve")
    assert second.status_code == 200
    assert second.json() == first
    with SessionLocal() as s:
        approvals = s.scalar(
            select(func.count()).select_from(AuditLog).where(AuditLog.action == "run.approve")
        )
    assert approvals == 1


def test_return_to_draft_discards_and_resubmit_recomputes(api, monthly):
    owner, juan, ana = monthly
    run_id = create_run(api, owner).json()["id"]
    url = f"/api/v1/runs/{run_id}/inputs"
    api.put(url, json={"inputs": [{"employee_id": ana["id"], "days_worked": "10"}]}, headers=owner)
    act(api, owner, run_id, "submit")
    run = act(api, owner, run_id, "return-to-draft").json()
    assert run["status"] == "draft"
    assert run["payslips"] == []
    api.put(url, json={"inputs": [{"employee_id": ana["id"], "days_worked": "20"}]}, headers=owner)
    run = act(api, owner, run_id, "submit").json()
    assert slips_by_name(run)["Ana Reyes"]["gross"] == "12000.00"


def test_inputs_only_for_own_daily_employees(api, monthly):
    owner, juan, ana = monthly
    run_id = create_run(api, owner).json()["id"]
    url = f"/api/v1/runs/{run_id}/inputs"
    monthly_rate = {"inputs": [{"employee_id": juan["id"], "days_worked": "20"}]}
    assert api.put(url, json=monthly_rate, headers=owner).status_code == 422
    stranger = signup_owner(api, "x@example.com")
    other = add_employee(api, stranger, pay_type="daily", rate="500.00")
    theirs = {"inputs": [{"employee_id": other["id"], "days_worked": "20"}]}
    assert api.put(url, json=theirs, headers=owner).status_code == 404
    bad = {"inputs": [{"employee_id": ana["id"], "days_worked": "-1"}]}
    assert api.put(url, json=bad, headers=owner).status_code == 422


def approved_run(api, owner, ana, key="key-nov-2026", days="20", **body):
    run_id = create_run(api, owner, key=key, **body).json()["id"]
    if ana:
        api.put(
            f"/api/v1/runs/{run_id}/inputs",
            json={"inputs": [{"employee_id": ana["id"], "days_worked": days}]},
            headers=owner,
        )
    act(api, owner, run_id, "submit")
    act(api, owner, run_id, "approve")
    return run_id


def test_void_then_redo(api, monthly):
    owner, juan, ana = monthly
    run_id = approved_run(api, owner, ana)
    assert act(api, owner, run_id, "void").status_code == 422  # reason required
    run = act(api, owner, run_id, "void", reason="wrong days for Ana").json()
    assert run["status"] == "voided"
    assert run["void_reason"] == "wrong days for Ana"
    assert len(run["payslips"]) == 2  # kept for the record
    # The period is free again.
    assert create_run(api, owner, key="redo-nov-2026").status_code == 201


def test_runs_of_another_business_are_404(api, monthly):
    owner, juan, ana = monthly
    run_id = create_run(api, owner).json()["id"]
    other = signup_owner(api, "other@example.com")
    assert api.get(f"/api/v1/runs/{run_id}", headers=other).status_code == 404
    assert act(api, other, run_id, "submit").status_code == 404
    assert api.get("/api/v1/runs", headers=other).json() == []


def test_new_employee_edits_never_change_approved_payslips(api, monthly):
    owner, juan, ana = monthly
    run_id = approved_run(api, owner, ana)
    api.patch(f"/api/v1/employees/{juan['id']}", json={"rate": "99999.00"}, headers=owner)
    run = api.get(f"/api/v1/runs/{run_id}", headers=owner).json()
    assert slips_by_name(run)["Juan dela Cruz"]["gross"] == "25000.00"


# --- semi-monthly --------------------------------------------------------------------------


@pytest.fixture
def semi(api):
    owner = signup_owner(api, "semi@example.com", pay_frequency="semi_monthly")
    juan = add_employee(api, owner)
    return owner, juan


def test_semi_monthly_contributions_come_out_in_cutoff_2(api, semi):
    owner, juan = semi
    assert create_run(api, owner, key="no-cutoff-key").status_code == 422  # cutoff required

    c2 = create_run(api, owner, key="cutoff-2-key", cutoff=2, pay_date="2026-11-30").json()
    assert (c2["period_start"], c2["period_end"]) == ("2026-11-16", "2026-11-30")
    r = act(api, owner, c2["id"], "submit")
    assert r.status_code == 409
    assert code(r) == "cutoff_1_not_approved"

    c1_id = approved_run(api, owner, None, key="cutoff-1-key", cutoff=1, pay_date="2026-11-15")
    c1 = slips_by_name(api.get(f"/api/v1/runs/{c1_id}", headers=owner).json())["Juan dela Cruz"]
    assert c1["gross"] == "12500.00"
    assert (c1["sss"], c1["philhealth"], c1["pagibig"]) == ("0.00", "0.00", "0.00")
    assert c1["withholding_tax"] == "312.45"  # semi-monthly table: 15% x (12,500 - 10,417)

    c2 = slips_by_name(act(api, owner, c2["id"], "submit").json())["Juan dela Cruz"]
    # Contributions on the month's total of 25,000.
    assert (c2["sss"], c2["philhealth"], c2["pagibig"]) == ("1250.00", "625.00", "200.00")
    assert c2["taxable"] == "10425.00"
    assert c2["withholding_tax"] == "1.20"
    assert c2["net"] == "10423.80"


def test_cutoff_halves_add_up_to_the_monthly_rate(api):
    owner = signup_owner(api, "odd@example.com", pay_frequency="semi_monthly")
    add_employee(api, owner, rate="25000.01")
    c1 = approved_run(api, owner, None, key="cutoff-1-key", cutoff=1, pay_date="2026-11-15")
    c2 = approved_run(api, owner, None, key="cutoff-2-key", cutoff=2, pay_date="2026-11-30")
    halves = [
        slips_by_name(api.get(f"/api/v1/runs/{r}", headers=owner).json())["Juan dela Cruz"]
        for r in (c1, c2)
    ]
    assert [h["gross"] for h in halves] == ["12500.01", "12500.00"]


def test_cutoff_1_cannot_be_voided_while_cutoff_2_is_live(api, semi):
    owner, juan = semi
    c1 = approved_run(api, owner, None, key="cutoff-1-key", cutoff=1, pay_date="2026-11-15")
    create_run(api, owner, key="cutoff-2-key", cutoff=2, pay_date="2026-11-30")
    r = act(api, owner, c1, "void", reason="fix cutoff 1")
    assert r.status_code == 409
    assert code(r) == "cutoff_2_depends"


def test_deductions_bigger_than_pay_are_refused(api):
    owner = signup_owner(api, "semi@example.com", pay_frequency="semi_monthly")
    ana = add_employee(api, owner, full_name="Ana Reyes", pay_type="daily", rate="600.00")
    approved_run(api, owner, ana, key="cutoff-1-key", days="12", cutoff=1, pay_date="2026-11-15")
    c2 = create_run(api, owner, key="cutoff-2-key", cutoff=2, pay_date="2026-11-30").json()["id"]
    api.put(
        f"/api/v1/runs/{c2}/inputs",
        json={"inputs": [{"employee_id": ana["id"], "days_worked": "0.5"}]},
        headers=owner,
    )
    r = act(api, owner, c2, "submit")
    assert r.status_code == 422
    assert code(r) == "negative_net_pay"
    assert "Ana Reyes" in r.json()["error"]["message"]
    assert api.get(f"/api/v1/runs/{c2}", headers=owner).json()["status"] == "draft"


# --- audit ---------------------------------------------------------------------------------


def test_audit_log_newest_first_with_before_and_after(api, monthly):
    owner, juan, ana = monthly
    api.patch(f"/api/v1/employees/{juan['id']}", json={"rate": "30000.00"}, headers=owner)
    entries = api.get("/api/v1/audit", headers=owner).json()
    assert [e["action"] for e in entries] == [
        "employee.update",
        "employee.create",
        "employee.create",
    ]
    assert entries[0]["before"]["rate"] == "25000.00"
    assert entries[0]["after"]["rate"] == "30000.00"
    page = api.get("/api/v1/audit?limit=1&offset=1", headers=owner).json()
    assert [e["action"] for e in page] == ["employee.create"]


def test_audit_log_is_per_business(api, monthly):
    other = signup_owner(api, "other@example.com")
    assert api.get("/api/v1/audit", headers=other).json() == []


@pytest.mark.parametrize("sql", ["UPDATE audit_log SET action = 'x'", "DELETE FROM audit_log"])
def test_database_refuses_to_change_audit_entries(api, monthly, sql):
    with pytest.raises(DBAPIError, match="append-only"), engine.begin() as conn:
        conn.execute(text(sql))
