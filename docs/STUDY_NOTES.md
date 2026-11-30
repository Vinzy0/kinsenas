# Kinsenas Study Notes

Plain-English notes so you can explain every part of this repo without looking. Updated every phase.

## How the code works (so far)

Phase 0 is only the skeleton. There is one endpoint, `GET /api/v1/healthz`, in `src/kinsenas/main.py`. It returns `{"status": "ok"}` so tools (Docker, a load balancer, uptime checks) can ask "is the app alive?".

The interesting parts (rate tables, the engine, auth, payroll runs) arrive in later phases and get explained here when they land.

## The project layout

| Path | What it is |
|---|---|
| `pyproject.toml` | The project's ID card: name, Python version, dependencies, and settings for ruff and pytest. |
| `uv.lock` | The exact version of every dependency, so your laptop, CI and Docker install the same thing. Never edit by hand. |
| `.python-version` | Tells uv to use Python 3.12. |
| `src/kinsenas/` | The app code. The `src/` folder stops tests from importing the code by accident from the wrong place. |
| `tests/` | pytest tests. |
| `docs/` | Constitution, spec, plan and these notes. |

## uv in one minute

uv replaces pip, venv and pyenv in one fast tool.

- `uv sync` reads `pyproject.toml` and `uv.lock`, downloads Python 3.12 if needed, creates `.venv/`, and installs everything.
- `uv add fastapi` adds a dependency and updates the lock file. `uv add --dev pytest` adds one only needed for development.
- `uv run pytest` runs a command inside the project's venv without you activating it.

## Docker, line by line

Docker packs the app and everything it needs into an **image**. A running image is a **container**. The same image runs the same on your laptop, in CI and on the VPS.

### `Dockerfile`

This is a **multi-stage build**: stage 1 has the tools to install things, stage 2 copies only the result. The final image is smaller and has fewer things an attacker could use.

```dockerfile
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim AS build
```
Start from an image that already has Python 3.12 and uv on Debian "trixie" (slim = minimal). Name this stage `build`.

```dockerfile
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0
```
Three uv settings. Compile `.py` files to bytecode now so the app starts faster. Copy files instead of linking them, because the venv gets copied to another stage. Never download a Python, use the one in the image.

```dockerfile
WORKDIR /app
```
Every following command runs in `/app` (created if missing).

```dockerfile
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --no-install-project
```
Copy only the dependency files first, then install only the dependencies (not our code, not dev tools). `--locked` fails if `uv.lock` is out of date instead of silently changing versions.

Why copy these first? Docker caches each step. If you only change your code, these two steps are reused from cache and the build takes seconds instead of minutes.

```dockerfile
COPY src ./src
RUN uv sync --locked --no-dev --no-editable
```
Now copy our code and install it into the venv. `--no-editable` copies the code into the venv instead of pointing at `src/`, so the venv works on its own.

```dockerfile
FROM python:3.12-slim-trixie
```
Stage 2 starts fresh from a plain Python image. Nothing from stage 1 comes along unless we copy it, so uv and the build caches are left behind.

```dockerfile
RUN useradd --create-home --uid 1000 app
```
Create a normal user called `app`. By default containers run as root, and if someone breaks into the app, root makes their life much easier.

```dockerfile
COPY --from=build --chown=app:app /app/.venv /app/.venv
```
Copy only the finished venv from stage 1, owned by the `app` user.

```dockerfile
ENV PATH="/app/.venv/bin:$PATH"
```
Put the venv's programs first on the PATH, so `uvicorn` means the one we installed.

```dockerfile
USER app
```
Everything from here on, including the running app, runs as `app`, not root.

```dockerfile
EXPOSE 8000
```
Documents that the app listens on port 8000. It doesn't open anything by itself; `compose.yaml` does that.

```dockerfile
CMD ["uvicorn", "kinsenas.main:app", "--host", "0.0.0.0", "--port", "8000"]
```
The command the container runs. uvicorn is the web server that runs FastAPI. `0.0.0.0` means "accept connections from outside the container". With `127.0.0.1` only the container itself could reach it.

### `.dockerignore`

Files Docker never sends into the build: `.git`, your local `.venv` (Windows binaries would break a Linux image), `.env` (secrets must never end up inside an image), and caches.

### `compose.yaml`

Compose starts several containers together. Ours: the app and Postgres.

- `app.build: .` builds the image from the `Dockerfile` in this folder.
- `ports: "8000:8000"` connects port 8000 on your laptop to port 8000 in the container.
- `DATABASE_URL` tells the app where the database is. The host is `db`, the service name, because Compose gives each service a hostname on a private network. Not used until Phase 3.
- `${POSTGRES_PASSWORD:?...}` reads the password from your `.env` file and refuses to start if it's missing, instead of silently using an empty password.
- `depends_on ... service_healthy` makes the app wait until Postgres is actually ready, not just started.
- `db.image: postgres:18` uses the official Postgres image.
- `volumes: pgdata:/var/lib/postgresql` stores the database in a named volume, so your data survives `docker compose down`. (`docker compose down -v` deletes it.)
- `healthcheck` runs `pg_isready` every 5 seconds, which is how Compose knows Postgres is healthy.
- Postgres has no `ports:` entry on purpose: only the app can reach it, not the internet.

### Try it

```sh
cp .env.example .env
docker compose up --build
# open http://localhost:8000/api/v1/healthz
docker compose down
```

## CI, line by line (`.github/workflows/ci.yml`)

GitHub Actions runs this on GitHub's computers every time you push or open a pull request. A red X means something broke.

- `on: push, pull_request`: when to run.
- `permissions: contents: read`: the workflow can read the code but not change the repo. Least privilege.
- Job `test` on `ubuntu-latest`:
  - `actions/checkout` downloads the code.
  - `astral-sh/setup-uv` installs uv.
  - `uv sync --locked` installs exactly the locked versions, or fails if the lock is stale.
  - `ruff check .` finds bugs and style problems. `ruff format --check .` fails if code isn't formatted.
  - `pytest` runs the tests.
- Job `docker` builds the image, so a broken `Dockerfile` is caught before deploy day. The two jobs run in parallel.

## pre-commit

`.pre-commit-config.yaml` runs checks every time you `git commit`, before the commit is made: valid YAML, files end with a newline, no trailing spaces, **no private keys**, no huge files, then ruff fixes and formats the code. If a hook changes a file, the commit stops so you can look at the change and commit again.

Set it up once per clone: `uv run pre-commit install`.

## The no-float test

`tests/test_no_floats.py` reads every Python file in `src/kinsenas/` as a syntax tree (`ast`) and fails if it finds the name `float` or a decimal literal like `0.05`. That's how Constitution rule 2 ("money is never a float") is enforced by a machine, not by memory.

Why floats are dangerous for money: computers store `0.1` in binary as an approximation, so `0.1 + 0.2` is `0.30000000000000004`. `Decimal("0.1") + Decimal("0.2")` is exactly `Decimal("0.3")`.

## The 3 hardest parts

Filled in when the engine and payroll runs exist (Phases 2 and 4).

## 10 interview questions

Filled in as the project grows. Final list in Phase 6.
