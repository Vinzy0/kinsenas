# Kinsenas Constitution

These are the rules every change to Kinsenas must follow. If a feature conflicts with one of them, the feature loses.

## 1. What Kinsenas is

A Philippine payroll engine with a small web app on top. It is open source (MIT) and exists to show backend correctness and reliability. The calculator UI is not the point; the engine behind it is.

## 2. Money

- Money is always `Decimal`. A `float` must never touch a peso amount, a rate, or a result. Lint and tests enforce this.
- Every rounding rule lives in one module (`kinsenas/engine/money.py`). Each rule names the agency rule it follows and links to it in `rates/SOURCES.md`.
- No other module rounds money. It calls `money.py`.

## 3. Rates are data, not code

- Every contribution and tax number comes from a versioned YAML file with an effective date, for example `rates/sss/2026-01-01.yaml`.
- The engine picks the newest table whose effective date is on or before the date that governs the calculation (see SPEC, "Which date picks the table").
- No rate, bracket, floor or ceiling is hardcoded in Python. Changing a rate means adding a file, not editing logic.
- Every number in `rates/` is transcribed from an official source recorded in `rates/SOURCES.md` (URL, document title, effective date). Nothing is written from memory. If a source is unclear or cannot be fetched, work stops and the question goes to Vince.

## 4. Payroll runs are idempotent

- Running or approving the same period twice must never create duplicate payslips.
- The database enforces this, not just the code: one active (non-voided) run per business per period, one payslip per employee per run, and a unique idempotency key per run-creating request.

## 5. Everything important is audited

- Every create, update, approve and void writes an audit log entry: who did it, what entity, when, and the before and after values.
- The audit log is append-only. No endpoint edits or deletes it.

## 6. Auth is ours and it is strict

- Passwords are hashed with Argon2. No auth SaaS.
- Access tokens are short-lived. Refresh tokens are stored hashed and rotate on use.
- Every route declares the role it needs (public, owner or employee). Every query is scoped to the caller's business, so one business can never see another's data.

## 7. Small and cheap to run

- The whole thing runs on one small VPS under PHP 500 per month: one app container, one Postgres, one reverse proxy with HTTPS.
- No service that costs money is added without Vince's approval.

## 8. Tested against reality

- Official worked examples from the agencies become golden tests in `tests/golden/`. They must always pass.
- Property-based tests (Hypothesis) check the invariants: net pay never exceeds gross, deductions never go negative, contributions never exceed their ceilings, results are always whole centavos.
- Public sample payslips and calculators are a sanity check only (docs/REALITY_CHECK.md), never the source of truth.

## 9. Built to be studied

- Vince must be able to explain every part of the engine without notes. `docs/STUDY_NOTES.md` explains the code in plain English and is updated with each phase.
- The README keeps a "What the AI got wrong" section with real mistakes caught in review. Only real ones.
- No em dashes in any written text.

## 10. Stack

Python 3.12 (managed with uv), FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL (SQLite only in tests), pytest, Hypothesis, ruff, pre-commit, Docker and Compose, GitHub Actions CI. Web UI: React with Vite, built to static files and served from the same box.
