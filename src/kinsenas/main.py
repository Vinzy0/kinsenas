from fastapi import FastAPI

app = FastAPI(title="Kinsenas")


@app.get("/api/v1/healthz")
def healthz() -> dict[str, str]:
    # shortcut: liveness only, add a DB ping once the DB exists (Phase 3)
    return {"status": "ok"}
