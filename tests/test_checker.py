from fastapi.testclient import TestClient

from kinsenas.main import app

client = TestClient(app)
URL = "/api/v1/checker/take-home"


def post(**body):
    return client.post(URL, json=body)


def test_monthly_salary_breakdown():
    r = post(monthly_salary="25000.00", on="2026-11-30")
    assert r.status_code == 200
    assert r.json() == {
        "gross": "25000.00",
        "sss": "1250.00",
        "philhealth": "625.00",
        "pagibig": "200.00",
        "taxable": "22925.00",
        "withholding_tax": "313.80",
        "net": "22611.20",
        "rate_versions": {
            "sss": "2025-01-01",
            "philhealth": "2024-01-01",
            "pagibig": "2024-02-01",
            "bir": "2023-01-01",
        },
    }


def test_daily_rate_uses_days_worked_for_gross_and_dole_factor_for_philhealth():
    r = post(daily_rate="600.00", days_worked="22", on="2026-11-30")
    body = r.json()
    assert body["gross"] == "13200.00"
    assert body["philhealth"] == "391.25"  # 600 x 313 / 12 = 15,650; 2.5% = 391.25
    assert body["sss"] == "650.00"  # 13,200 falls in the 12,750 to 13,249.99 row, MSC 13,000


def test_mwe_pays_no_withholding_tax():
    assert post(monthly_salary="50000.00", is_mwe=True).json()["withholding_tax"] == "0.00"


def test_defaults_to_today():
    assert post(monthly_salary="25000.00").status_code == 200


def test_salary_must_be_positive():
    r = post(monthly_salary="0")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_input"


def test_needs_exactly_one_way_of_paying():
    assert post().status_code == 422
    assert post(monthly_salary="1000.00", daily_rate="500.00", days_worked="2").status_code == 422
    assert post(daily_rate="500.00").status_code == 422


def test_rejects_non_numeric_and_sub_centavo_amounts():
    assert post(monthly_salary="lots").status_code == 422
    assert post(monthly_salary="1000.001").status_code == 422


def test_rejects_unknown_dole_factor():
    assert post(daily_rate="500.00", days_worked="20", emr_days=300).status_code == 422


def test_date_without_a_rate_table_names_the_agency():
    r = post(monthly_salary="25000.00", on="2024-06-30")
    assert r.status_code == 422
    assert r.json()["error"] == {
        "code": "no_rate_table",
        "message": "no sss rate table in effect on 2024-06-01",
    }


def test_tiny_salary_that_cannot_cover_contributions_is_a_clear_error():
    r = post(monthly_salary="100.00", on="2026-11-30")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "negative_net_pay"
