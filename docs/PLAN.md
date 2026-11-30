# Kinsenas Plan

Each phase ends with a stop: what changed, what I'm unsure about, and what Vince should test by hand. One feature branch per phase, one commit per logical change.

## Phase 0: repo skeleton
- [x] Ask Vince, then create public GitHub repo `Vinzy0/kinsenas` and confirm CI goes green
- [x] MIT license, `.gitignore`, `.env.example` (no real secrets)
- [x] uv project on Python 3.12: FastAPI, pytest, ruff (SQLAlchemy and Alembic join in Phase 3, Hypothesis in Phase 2, when first used)
- [x] `GET /api/v1/healthz` with one test, so the pipeline has something real to run
- [x] A test that fails if app code uses `float` (ruff has no rule for this)
- [x] pre-commit: ruff lint and format, plus private key and YAML checks
- [x] Dockerfile (multi-stage, non-root user) and `compose.yaml` (app + Postgres)
- [x] GitHub Actions: ruff, pytest, Docker build
- [x] README skeleton: what it is, how to run, decisions, "What the AI got wrong"
- [x] `docs/STUDY_NOTES.md`: explain every Docker and CI line in plain English

## Phase 1: rates and golden fixtures (no calculation code)
- [x] Find the current official source for SSS, PhilHealth and BIR withholding. Record URL, title and effective date in `rates/SOURCES.md`
- [x] Pag-IBIG: Circular 460, fetched through a real browser (scripts get a reCAPTCHA page)
- [x] For each agency, record its rounding rule and which date picks the table (SPEC section 3). No agency states a rounding rule; Vince chose half-up to the centavo
- [x] Transcribe each table into `rates/<agency>/<effective-date>.yaml` (SSS 2025, PhilHealth 2024, Pag-IBIG 2024, BIR 2018 and 2023)
- [x] Pydantic schema per agency, and a loader that picks the table in effect on a date
- [x] Loader tests: picks the right version, rejects malformed files, errors clearly when no table is in effect, catches transcription typos
- [x] Collect official worked examples into `tests/golden/` as data files (inputs plus expected outputs, with source)
- [x] Collect public calculator results into `docs/REALITY_CHECK.md` (1 usable so far, plus a slot for a real payslip)
- [x] Any unclear or unfetchable source: stop and list the question for Vince (rates/SOURCES.md, "Open questions")

## Phase 2: calculation engine (test-first)
- [x] `money.py`: Decimal helpers and the rounding rule (half-up, Vince's decision; no agency states one)
- [x] Failing golden tests from the Phase 1 fixtures
- [x] Failing Hypothesis property tests (net <= gross, no negative deductions, ceilings respected, whole centavos)
- [x] Implement SSS, PhilHealth, Pag-IBIG, then withholding tax, one at a time until tests pass
- [x] Semi-monthly cutoff logic (engine side: `basis=None` for cutoff 1; the run flow that feeds cutoff 2 lands in Phase 4)
- [x] Compare engine output with `docs/REALITY_CHECK.md` and explain every difference
- [x] `POST /api/v1/checker/take-home`
- [x] STUDY_NOTES: walk through one payslip calculation line by line

## Phase 3: auth and roles
- [x] Users, businesses, refresh tokens tables and Alembic migrations
- [x] Argon2 hashing, short-lived access tokens, rotating hashed refresh tokens
- [x] Signup, login, refresh, logout
- [x] Role dependency on every route, business scoping on every query (scoping is exercised by Phase 4's routes)
- [x] Rate limiting on signup and login
- [x] Tests for every 401, 403 and 404 path

## Phase 4: employees, runs, idempotency, audit
- [x] Employees CRUD and invite links
- [x] Payroll runs with the draft, review, approved, voided state machine
- [x] Unique constraints and `Idempotency-Key` handling, with tests that fire duplicate requests
- [x] Payslips, including cutoff 2 depending on cutoff 1
- [x] Append-only audit log for every create, update, approve and void
- [x] Run Postgres in Docker for integration tests

## Phase 5: minimal web UI
- [x] React with Vite, pastel-blocks design system
- [x] Take-home checker page
- [x] Owner flow: sign up, employees, run payroll, approve
- [x] Employee flow: accept invite, view payslips
- [x] Browser test of the main flows

## Phase 6: deploy and write-up
- [ ] Ask Vince before picking or paying for a VPS (budget under PHP 500 per month)
- [x] Compose for the VPS, Caddy for HTTPS, nightly Postgres backup (written and tested locally, incl. a restore; see docs/DEPLOY.md)
- [ ] Actually deploy, once Vince picks a VPS and a domain
- [x] README: every major decision and its tradeoff, and the final "What the AI got wrong"
- [x] STUDY_NOTES: 10 interview questions with short answers
