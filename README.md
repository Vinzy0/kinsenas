# Kinsenas

A Philippine payroll engine and small web app. Type a salary and see SSS, PhilHealth, Pag-IBIG, withholding tax and take-home pay. Or run payroll for a tiny business and let employees see their payslips.

The point of this project is backend correctness: money as `Decimal`, government rates as versioned data with sources, payroll runs that can't double-pay, and an audit log for everything.

**Status:** Phase 0 (project skeleton). See [docs/PLAN.md](docs/PLAN.md).

## Run it

You need [uv](https://docs.astral.sh/uv/) and Docker.

```sh
uv sync                                   # install Python 3.12 and dependencies
uv run pytest                             # run the tests
uv run uvicorn kinsenas.main:app --reload # dev server on http://localhost:8000
docker compose up --build                 # app + Postgres, like production
```

Then open http://localhost:8000/api/v1/healthz.

## Docs

- [Constitution](docs/CONSTITUTION.md): the rules every change follows
- [Spec](docs/SPEC.md): what v1 does
- [Plan](docs/PLAN.md): phases and progress
- [Study notes](docs/STUDY_NOTES.md): how the code works, in plain English

## Key decisions

Filled in as each phase lands. Each entry: the decision, the alternative, and why.

## What the AI got wrong

Real mistakes an AI coding agent made in this repo, caught in review, and how they were fixed. Only real ones.

- None yet.

## License

MIT. See [LICENSE](LICENSE).
