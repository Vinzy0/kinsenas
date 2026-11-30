import pytest

from kinsenas import main


def test_web_app_pages_and_api_404s(api):
    if not main.WEB_DIR.is_dir():
        pytest.skip("web/dist not built (cd web && npm run build)")
    assert api.get("/").headers["content-type"].startswith("text/html")
    assert api.get("/invite/some-token").headers["content-type"].startswith("text/html")
    r = api.get("/api/v1/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"
    assert api.get("/..%2f..%2fpyproject.toml").headers["content-type"].startswith("text/html")
