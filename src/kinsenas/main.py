import uuid

from fastapi import FastAPI
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from kinsenas import auth, checker, errors
from kinsenas.auth import AnyUser, DbSession
from kinsenas.errors import ApiError
from kinsenas.models import Business

app = FastAPI(title="Kinsenas")
errors.install(app)
app.include_router(checker.router)
app.include_router(auth.router)


@app.get("/api/v1/healthz")
def healthz(session: DbSession) -> dict[str, str]:
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise ApiError(503, "db_unavailable", "database is not reachable") from None
    return {"status": "ok"}


class MeOut(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    business_id: uuid.UUID
    business_name: str
    pay_frequency: str


@app.get("/api/v1/me")
def me(user: AnyUser, session: DbSession) -> MeOut:
    business = session.get(Business, user.business_id)
    return MeOut(
        id=user.id,
        email=user.email,
        role=user.role,
        business_id=business.id,
        business_name=business.name,
        pay_frequency=business.pay_frequency,
    )
