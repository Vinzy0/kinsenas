from fastapi import FastAPI

from kinsenas import checker, errors

app = FastAPI(title="Kinsenas")
errors.install(app)
app.include_router(checker.router)


@app.get("/api/v1/healthz")
def healthz() -> dict[str, str]:
    # shortcut: liveness only, add a DB ping once the DB exists (Phase 3)
    return {"status": "ok"}
