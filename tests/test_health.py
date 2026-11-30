def test_healthz_checks_the_database(api):
    response = api.get("/api/v1/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
