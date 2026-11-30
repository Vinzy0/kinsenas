import os
import uuid
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from kinsenas import audit, auth, checker, employees, errors, payslips, runs
from kinsenas.auth import AnyUser, DbSession
from kinsenas.errors import ApiError
from kinsenas.models import Business

app = FastAPI(title="Kinsenas")
errors.install(app)
app.include_router(checker.router)
app.include_router(auth.router)
for module in (employees, runs, payslips, audit):
    app.include_router(module.router)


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
    employee_id: uuid.UUID | None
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
        employee_id=user.employee_id,
        business_id=business.id,
        business_name=business.name,
        pay_frequency=business.pay_frequency,
    )


# The built web app (web/dist). Registered last, so every /api route above wins.
WEB_DIR = Path(os.environ.get("KINSENAS_WEB_DIR", Path(__file__).parents[2] / "web" / "dist"))
if WEB_DIR.is_dir():
    app.mount("/assets", StaticFiles(directory=WEB_DIR / "assets"), name="assets")

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def web_app(path: str) -> FileResponse:
        if path.startswith("api/"):
            raise ApiError(404, "not_found", "no such API route")
        file = (WEB_DIR / path).resolve()
        if path and file.is_file() and WEB_DIR.resolve() in file.parents:
            return FileResponse(file)  # favicon and other files in web/public
        return FileResponse(WEB_DIR / "index.html")  # the app's own pages, like /app or /invite/x
