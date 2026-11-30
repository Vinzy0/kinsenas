from datetime import timedelta

import jwt
import pytest
from sqlalchemy import select

from kinsenas import auth, config
from kinsenas.db import SessionLocal
from kinsenas.errors import ApiError
from kinsenas.models import RefreshToken, User

OWNER = {
    "email": "Owner@Example.com",
    "password": "correct horse battery",
    "business_name": "Sari-sari ni Aling Nena",
    "pay_frequency": "semi_monthly",
}


def signup(api, **overrides):
    return api.post("/api/v1/auth/signup", json={**OWNER, **overrides})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def refresh_with(api, raw):
    """Call refresh presenting exactly this refresh token, whatever is in the cookie jar."""
    api.cookies.clear()
    return api.post("/api/v1/auth/refresh", headers={"Cookie": f"{auth.COOKIE}={raw}"})


def code(response):
    return response.json()["error"]["code"]


def test_signup_creates_owner_and_business_and_logs_in(api):
    r = signup(api)
    assert r.status_code == 201
    assert auth.COOKIE in r.cookies
    me = api.get("/api/v1/me", headers=bearer(r.json()["access_token"])).json()
    assert me["email"] == "owner@example.com"  # stored lowercase
    assert me["role"] == "owner"
    assert me["business_name"] == "Sari-sari ni Aling Nena"
    assert me["pay_frequency"] == "semi_monthly"


def test_password_is_stored_as_argon2_hash_only(api):
    signup(api)
    with SessionLocal() as s:
        stored = s.scalar(select(User.password_hash))
    assert stored.startswith("$argon2")
    assert OWNER["password"] not in stored


def test_duplicate_email_is_409_even_with_different_case(api):
    signup(api)
    r = signup(api, email="OWNER@example.com")
    assert r.status_code == 409
    assert code(r) == "email_taken"


@pytest.mark.parametrize(
    "bad",
    [
        {"email": "not-an-email"},
        {"password": "short"},
        {"pay_frequency": "weekly"},
        {"business_name": ""},
        {"role": "owner"},  # unknown fields are rejected, so nobody can sneak in a role
    ],
)
def test_signup_validation(api, bad):
    r = signup(api, **bad)
    assert r.status_code == 422
    assert code(r) == "invalid_input"


def test_login_with_right_and_wrong_password(api):
    signup(api)
    ok = api.post(
        "/api/v1/auth/login", json={"email": "owner@example.com", "password": OWNER["password"]}
    )
    assert ok.status_code == 200
    assert ok.json()["token_type"] == "bearer"
    for body in [
        {"email": "owner@example.com", "password": "wrong password!"},
        {"email": "nobody@example.com", "password": OWNER["password"]},
    ]:
        r = api.post("/api/v1/auth/login", json=body)
        assert r.status_code == 401
        assert code(r) == "invalid_credentials"  # same answer, so emails can't be probed


def test_signup_and_login_are_rate_limited(api):
    for _ in range(auth.limit_auth.limit):
        api.post("/api/v1/auth/login", json={"email": "a@b.co", "password": "x"})
    r = api.post("/api/v1/auth/login", json={"email": "a@b.co", "password": "x"})
    assert r.status_code == 429
    assert code(r) == "rate_limited"


def test_refresh_rotates_the_token(api):
    signup(api)
    old = api.cookies[auth.COOKIE]
    r = api.post("/api/v1/auth/refresh")
    assert r.status_code == 200
    assert api.cookies[auth.COOKIE] != old
    assert api.get("/api/v1/me", headers=bearer(r.json()["access_token"])).status_code == 200


def test_reusing_an_old_refresh_token_ends_every_session(api):
    signup(api)
    stolen = api.cookies[auth.COOKIE]
    api.post("/api/v1/auth/refresh")  # the real user refreshes; `stolen` is now used up
    current = api.cookies[auth.COOKIE]

    assert refresh_with(api, stolen).status_code == 401
    # The real user's newer token was revoked too.
    assert refresh_with(api, current).status_code == 401


def test_expired_refresh_token_is_refused(api):
    signup(api)
    with SessionLocal() as s:
        row = s.scalar(select(RefreshToken))
        row.expires_at = auth.now() - timedelta(seconds=1)
        s.commit()
    assert api.post("/api/v1/auth/refresh").status_code == 401


def test_refresh_without_cookie_is_401(api):
    assert api.post("/api/v1/auth/refresh").status_code == 401


def test_logout_revokes_the_refresh_token(api):
    signup(api)
    raw = api.cookies[auth.COOKIE]
    assert api.post("/api/v1/auth/logout").status_code == 204
    assert refresh_with(api, raw).status_code == 401


def test_refresh_token_is_stored_hashed(api):
    signup(api)
    with SessionLocal() as s:
        stored = s.scalar(select(RefreshToken.token_hash))
    assert stored != api.cookies[auth.COOKIE]
    assert len(stored) == 64


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer not-a-jwt"},
        {"Authorization": "Basic abc"},
    ],
)
def test_me_needs_a_valid_access_token(api, headers):
    r = api.get("/api/v1/me", headers=headers)
    assert r.status_code == 401
    assert code(r) == "unauthorized"


def test_expired_or_forged_access_tokens_are_401(api):
    token = signup(api).json()["access_token"]
    claims = jwt.decode(token, config.JWT_SECRET, algorithms=["HS256"])
    expired = jwt.encode(
        {**claims, "exp": auth.now() - timedelta(seconds=1)}, config.JWT_SECRET, "HS256"
    )
    forged = jwt.encode(claims, "some-other-secret-that-is-long-enough-123", "HS256")
    unsigned = jwt.encode(claims, None, "none")
    for t in (expired, forged, unsigned):
        assert api.get("/api/v1/me", headers=bearer(t)).status_code == 401


def test_deactivated_user_loses_access(api):
    token = signup(api).json()["access_token"]
    with SessionLocal() as s:
        s.scalar(select(User)).is_active = False
        s.commit()
    assert api.get("/api/v1/me", headers=bearer(token)).status_code == 401


def test_role_check_is_403():
    owner = User(role="owner")
    assert auth.require("owner")(owner) is owner
    with pytest.raises(ApiError) as e:
        auth.require("employee")(owner)
    assert e.value.status == 403
