# Kinsenas

A Philippine payroll engine and small web app. Type a salary and see SSS, PhilHealth, Pag-IBIG, withholding tax and take-home pay. Or run payroll for a tiny business and let each employee see their own payslips.

The point of this project is backend correctness: money as `Decimal`, government rates as versioned data with official sources, payroll runs that can't double-pay, and an audit log nobody can edit.

**Status:** v1 built (Phases 0 to 5). Not deployed yet; the deploy setup is ready and tested locally ([docs/DEPLOY.md](docs/DEPLOY.md)). See [docs/PLAN.md](docs/PLAN.md).

## What it does

- **Take-home checker** (no login): monthly salary, or daily rate plus days worked. Shows every deduction and which official table each number came from.
- **Payroll for a small business**: an owner signs up, adds employees (monthly or daily rate), runs payroll once or twice a month (draft, review, approve), and can void a mistake with a reason.
- **Employees** join through a one-time invite link and see only their own approved payslips.
- **Activity log** of every change, enforced as append-only by the database.

## Run it

You need [uv](https://docs.astral.sh/uv/), Node 24 and Docker.

```sh
cp .env.example .env                          # then set real secrets
docker compose up --build                     # app + Postgres on http://localhost:8000
```

Development:

```sh
uv sync                                        # Python 3.12 and dependencies
docker compose --profile test up -d testdb     # throwaway Postgres for the tests
uv run pytest                                  # 136 tests
cd web && npm ci && npm run dev                # web app on :5173, API proxied to :8000
uv run --no-project --with playwright python e2e/main_flows.py   # browser test (app running)
```

## How it's built

| Part | Choice |
|---|---|
| API | FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, Postgres 18 |
| Auth | Argon2 passwords, 15-minute JWT access tokens, rotating hashed refresh tokens in HttpOnly cookies |
| Web | React + Vite + Tailwind, Pastel Blocks design system ([DESIGN.md](DESIGN.md)) |
| Tests | pytest (golden, property-based with Hypothesis, API, concurrency), Playwright browser test |
| Ops | Docker multi-stage build, Compose, Caddy for HTTPS, GitHub Actions, nightly `pg_dump` |

## Docs

- [Constitution](docs/CONSTITUTION.md): the rules every change follows
- [Spec](docs/SPEC.md): what v1 does, and every default that was chosen
- [Plan](docs/PLAN.md): phases and progress
- [Study notes](docs/STUDY_NOTES.md): how the code works, in plain English, plus interview questions
- [Rate sources](rates/SOURCES.md): every official document behind every number
- [Reality check](docs/REALITY_CHECK.md): Kinsenas compared with public calculators
- [Deploy](docs/DEPLOY.md): how to put it on a VPS

## Key decisions

Each entry: the decision, the alternative, and why.

- **Rates live in dated YAML files, not code.** Alternative: constants in Python. A rate change becomes a new file with a date, reviewed like data, and old tables stay for back-dated payroll.
- **The loader reads YAML numbers as `Decimal`, and a test bans `float` in app code.** Alternative: convert floats later. By then `0.15` is already slightly wrong.
- **Each agency's table is picked by the date that agency uses.** BIR uses the pay date; SSS, PhilHealth and Pag-IBIG use the contribution month. Alternative: one date for all. That would be simpler and wrong for late payrolls around a rate change.
- **Rounding is half-up to the centavo, on each final amount only.** No agency publishes a rule, so this is a documented assumption, kept in one function (`money.py`).
- **Tests check the patterns of the official tables** (SSS steps, BIR bracket edges). A typo in a table is the most likely bug in a payroll engine, so it gets its own tests.
- **Double payroll is stopped by the database, not by Python.** An `Idempotency-Key` unique constraint plus a partial unique index on the period. Alternative: "check, then insert" in code, which two simultaneous requests can both pass. Tested with 8 parallel requests.
- **Semi-monthly: all contributions in cutoff 2, on the month's total.** Alternative: split them in half each cutoff. Daily-rate pay for the month isn't known until the month ends, so splitting would need corrections later. Tradeoff: cutoff 1's withholding tax is a bit higher.
- **Payslips store a snapshot** (name, rate, days, table versions). Editing an employee later never changes a payslip that was already approved.
- **The audit log is append-only at the database level** (a trigger refuses UPDATE and DELETE). Alternative: just don't write an edit endpoint. The trigger also stops our own bugs.
- **Access token in memory, refresh token in an HttpOnly cookie.** Alternative: a token in localStorage, which any injected script can read. Reusing an old refresh token ends every session for that user (theft detection).
- **One container serves the API and the web app.** Alternative: separate frontend hosting. One origin means no CORS and cookies that just work, and one thing to deploy.
- **A tiny in-memory rate limiter instead of Redis.** Fine for one app process; the limit is written down in the code and in DEPLOY.md.
- **The old BIR table (2018 to 2022) is kept.** BIR's only official worked examples use it, so they become golden tests and also prove the date-based table selection works.

## What the AI got wrong

Real mistakes an AI coding agent made in this repo, caught in review or by tests, and how they were fixed. Only real ones.

- **Assumed every agency picks its table by pay date.** The first spec said so. The official documents disagree: only BIR uses the pay date. Caught while reading the sources in Phase 1; the spec and the rate files (`applies_by`) were fixed.
- **Assumed contributions for daily-rate workers use their actual monthly pay.** PhilHealth Circular 2020-0005 says daily-paid employees use DOLE's Equivalent Monthly Rate. Caught in Phase 1, before any engine code depended on it.
- **A commit swallowed files it didn't describe.** All files were still staged after a pre-commit run, so a "uv project" commit also contained Docker and CI files. Caught with `git log --stat` before pushing; the local commits were redone.
- **Pinned a GitHub Action version that doesn't exist** (`astral-sh/setup-uv@v10`; that action only publishes full versions like `v10.4.0`). CI could not run at all until it was found in the first CI log and fixed.
- **Semi-monthly halves could add up to one centavo more than the monthly rate.** Each half of 25,000.01 was rounded on its own (12,500.01 twice). Caught in code review; cutoff 2 now gets "the rest", with a test.

## License

MIT. See [LICENSE](LICENSE).
