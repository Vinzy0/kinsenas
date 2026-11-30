"""Test setup. Database tests need Postgres: docker compose --profile test up -d testdb"""

import os

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://postgres:test@127.0.0.1:5433/kinsenas_test"
)
os.environ.setdefault("KINSENAS_JWT_SECRET", "test-only-secret-that-is-long-enough-1234567890")
os.environ.setdefault("KINSENAS_SECURE_COOKIES", "false")

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.exc import OperationalError  # noqa: E402

from kinsenas import auth  # noqa: E402
from kinsenas.db import Base, engine  # noqa: E402
from kinsenas.main import app  # noqa: E402


@pytest.fixture(scope="session")
def migrated_db():
    """A fresh schema built by running every migration, so the migrations are tested too."""
    try:
        with engine.begin() as conn:
            conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    except OperationalError as e:
        pytest.fail(
            f"test database not reachable ({e.orig}). "
            "Start it: docker compose --profile test up -d testdb"
        )
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
def api(migrated_db):
    """A test client on an empty database with rate limits reset."""
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    auth.limit_auth.hits.clear()
    with TestClient(app) as client:
        yield client


def signup_owner(api, email="owner@example.com", pay_frequency="monthly") -> dict:
    """Sign up a business owner and return their Authorization header."""
    r = api.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "password": "correct horse battery",
            "business_name": f"Business of {email}",
            "pay_frequency": pay_frequency,
        },
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def add_employee(api, owner, **fields) -> dict:
    body = {"full_name": "Juan dela Cruz", "pay_type": "monthly", "rate": "25000.00"}
    body |= {"hired_on": "2026-01-05", **fields}
    r = api.post("/api/v1/employees", json=body, headers=owner)
    assert r.status_code == 201, r.text
    return r.json()
