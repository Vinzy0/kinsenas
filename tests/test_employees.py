from datetime import timedelta

import pytest
from conftest import add_employee, signup_owner
from sqlalchemy import select

from kinsenas.auth import now
from kinsenas.db import SessionLocal
from kinsenas.models import Invite


def code(r):
    return r.json()["error"]["code"]


def test_owner_creates_lists_reads_and_edits_employees(api):
    owner = signup_owner(api)
    e = add_employee(api, owner)
    assert e["rate"] == "25000.00"
    assert e["emr_days"] is None
    assert e["has_account"] is False

    daily = add_employee(api, owner, full_name="Ana Reyes", pay_type="daily", rate="600.00")
    assert daily["emr_days"] == 313  # DOLE default for a 6-day week

    names = [x["full_name"] for x in api.get("/api/v1/employees", headers=owner).json()]
    assert names == ["Ana Reyes", "Juan dela Cruz"]

    r = api.patch(f"/api/v1/employees/{e['id']}", json={"rate": "27000.00"}, headers=owner)
    assert r.json()["rate"] == "27000.00"
    assert api.get(f"/api/v1/employees/{e['id']}", headers=owner).json()["rate"] == "27000.00"


@pytest.mark.parametrize(
    "bad",
    [
        {"rate": "0"},
        {"rate": "-5.00"},
        {"rate": "100.001"},
        {"pay_type": "hourly"},
        {"emr_days": 313},  # monthly-rate workers have no DOLE factor
        {"pay_type": "daily", "emr_days": 300},  # not a DOLE factor
        {"full_name": ""},
        {"business_id": "00000000-0000-0000-0000-000000000000"},  # can't pick a business
    ],
)
def test_employee_validation(api, bad):
    owner = signup_owner(api)
    body = {"full_name": "X", "pay_type": "monthly", "rate": "100.00", "hired_on": "2026-01-01"}
    r = api.post("/api/v1/employees", json=body | bad, headers=owner)
    assert r.status_code == 422


def test_patch_rejects_nulls_and_factor_on_monthly(api):
    owner = signup_owner(api)
    e = add_employee(api, owner)
    url = f"/api/v1/employees/{e['id']}"
    assert api.patch(url, json={"rate": None}, headers=owner).status_code == 422
    assert api.patch(url, json={"emr_days": 261}, headers=owner).status_code == 422
    assert api.patch(url, json={"pay_type": "daily"}, headers=owner).status_code == 422


def test_other_business_sees_404_not_403(api):
    a = signup_owner(api, "a@example.com")
    b = signup_owner(api, "b@example.com")
    e = add_employee(api, a)
    url = f"/api/v1/employees/{e['id']}"
    for r in [
        api.get(url, headers=b),
        api.patch(url, json={"rate": "1.00"}, headers=b),
        api.post(f"{url}/invite", headers=b),
    ]:
        assert r.status_code == 404
    assert api.get("/api/v1/employees", headers=b).json() == []


def test_employee_routes_need_login(api):
    assert api.get("/api/v1/employees").status_code == 401


def invite_and_accept(api, owner, employee_id, email="juan@example.com"):
    token = api.post(f"/api/v1/employees/{employee_id}/invite", headers=owner).json()["token"]
    r = api.post(
        f"/api/v1/invites/{token}/accept",
        json={"email": email, "password": "employee password"},
    )
    return token, r


def test_invite_creates_an_employee_login(api):
    owner = signup_owner(api)
    e = add_employee(api, owner)
    token, r = invite_and_accept(api, owner, e["id"])
    assert r.status_code == 201
    me = api.get("/api/v1/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"})
    assert me.json()["role"] == "employee"
    assert me.json()["employee_id"] == e["id"]
    assert api.get(f"/api/v1/employees/{e['id']}", headers=owner).json()["has_account"]

    # The link is single-use, and a joined employee can't be invited again.
    again = api.post(
        f"/api/v1/invites/{token}/accept", json={"email": "x@example.com", "password": "x" * 12}
    )
    assert again.status_code == 410
    assert api.post(f"/api/v1/employees/{e['id']}/invite", headers=owner).status_code == 409


def test_expired_and_unknown_invites(api):
    owner = signup_owner(api)
    e = add_employee(api, owner)
    token = api.post(f"/api/v1/employees/{e['id']}/invite", headers=owner).json()["token"]
    with SessionLocal() as s:
        s.scalar(select(Invite)).expires_at = now() - timedelta(seconds=1)
        s.commit()
    body = {"email": "juan@example.com", "password": "employee password"}
    assert api.post(f"/api/v1/invites/{token}/accept", json=body).status_code == 410
    assert api.post("/api/v1/invites/nope/accept", json=body).status_code == 404


def test_invite_token_is_stored_hashed(api):
    owner = signup_owner(api)
    e = add_employee(api, owner)
    token = api.post(f"/api/v1/employees/{e['id']}/invite", headers=owner).json()["token"]
    with SessionLocal() as s:
        assert s.scalar(select(Invite.token_hash)) != token


def test_employee_cannot_use_owner_routes(api):
    owner = signup_owner(api)
    e = add_employee(api, owner)
    _, r = invite_and_accept(api, owner, e["id"])
    employee = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert api.get("/api/v1/employees", headers=employee).status_code == 403
    assert api.get("/api/v1/runs", headers=employee).status_code == 403
    assert api.get("/api/v1/audit", headers=employee).status_code == 403
    assert api.get("/api/v1/me/payslips", headers=owner).status_code == 403
