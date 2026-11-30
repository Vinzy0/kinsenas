from conftest import add_employee, signup_owner
from test_employees import invite_and_accept
from test_runs import act, approved_run, create_run


def as_employee(r):
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_employee_sees_only_own_approved_payslips(api):
    owner = signup_owner(api)
    juan = add_employee(api, owner)
    maria = add_employee(api, owner, full_name="Maria Santos", rate="18000.00")
    _, r = invite_and_accept(api, owner, juan["id"])
    me = as_employee(r)

    draft = create_run(api, owner, key="october-run-key", month="2026-10", pay_date="2026-10-31")
    act(api, owner, draft.json()["id"], "submit")  # in review, not approved
    assert api.get("/api/v1/me/payslips", headers=me).json() == []

    run_id = approved_run(api, owner, None)
    slips = api.get("/api/v1/me/payslips", headers=me).json()
    assert [s["full_name"] for s in slips] == ["Juan dela Cruz"]
    assert slips[0]["net"] == "22611.20"
    assert slips[0]["pay_date"] == "2026-11-30"
    one = api.get(f"/api/v1/me/payslips/{slips[0]['id']}", headers=me)
    assert one.json() == slips[0]

    # Maria's payslip exists, but for Juan it is simply "not found".
    run = api.get(f"/api/v1/runs/{run_id}", headers=owner).json()
    marias = next(p["id"] for p in run["payslips"] if p["employee_id"] == maria["id"])
    assert api.get(f"/api/v1/me/payslips/{marias}", headers=me).status_code == 404


def test_voided_payslips_disappear_for_the_employee(api):
    owner = signup_owner(api)
    juan = add_employee(api, owner)
    _, r = invite_and_accept(api, owner, juan["id"])
    run_id = approved_run(api, owner, None)
    act(api, owner, run_id, "void", reason="wrong rate")
    assert api.get("/api/v1/me/payslips", headers=as_employee(r)).json() == []
