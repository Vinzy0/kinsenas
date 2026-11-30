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

## Rate tables (Phase 1)

### The idea
Government rates change (SSS went up every year from 2021 to 2025). If the numbers lived in Python, every change would mean editing logic and risking bugs. Instead, each agency's table is a YAML file named after the date it starts:

```
rates/
  sss/2025-01-01.yaml
  philhealth/2024-01-01.yaml
  pagibig/2024-02-01.yaml
  bir/2018-01-01.yaml   (old table, kept for BIR's worked examples)
  bir/2023-01-01.yaml   (current table)
  SOURCES.md            (where every number came from)
```

When SSS changes rates, you add `rates/sss/2027-01-01.yaml`. No code changes.

### How `src/kinsenas/rates.py` works
1. **Read YAML as Decimal.** Normal YAML turns `0.05` into a float. `_DecimalLoader` overrides that one rule so it becomes `Decimal("0.05")`, exact.
2. **Validate with Pydantic.** Each agency has a schema (`SssTable`, `PhilHealthTable`, `PagibigTable`, `BirTable`). Pydantic rejects missing fields, extra fields, rates outside 0 to 1, and brackets that don't start at 0 or don't go up. `extra="forbid"` means a typo like `rat: 0.15` is an error, not silently ignored.
3. **File name must match the date inside.** `2023-01-01.yaml` must say `effective: 2023-01-01`, so the two can't drift apart.
4. **Pick by date.** `table_in_effect(tables, "bir", some_date)` returns the newest table whose `effective` is on or before that date. Before the first table, it raises `NoRateTable` with a clear message instead of guessing.

`load_tables()` loads everything at once, so a broken file crashes at startup, not in the middle of someone's payroll.

### Which date picks the table?
The agencies don't agree:
- **BIR** uses the **pay date**: "compensation paid starting January 1, 2023".
- **SSS, PhilHealth and Pag-IBIG** use the **contribution month**: "the applicable month", "for the period".

So a salary for December 2022 paid on January 5, 2023 uses the 2023 tax table but December's SSS table. Each YAML file records this in `applies_by`.

### Testing the data, not just the code
A typo in a table is the most likely bug in this whole project. Two tests catch them using patterns the official tables follow:
- **SSS:** every row's employee share is the same fraction of its salary credit, and credits go up by exactly 500. Change one `675.00` to `657.00` and the test fails (this was tried).
- **BIR Annex E:** at each bracket edge, the old bracket and the new bracket give the same tax. If one number is mistyped, the edges don't meet.

### Golden fixtures (`tests/golden/`)
Each case has inputs, the official expected answer and its source. Two kinds:
- `official_example`: a worked computation the agency published (BIR Illustration 8, PhilHealth's advisory amounts).
- `table_value`: a number printed in the official table (SSS publishes no worked examples, so its table rows are the answer).

In Phase 1 the tests only check that these files are well-formed. In Phase 2 the engine must reproduce every one exactly.

## The 3 hardest parts

Filled in when the engine and payroll runs exist (Phases 2 and 4).

## 10 interview questions

Filled in as the project grows. Final list in Phase 6.
