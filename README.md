# Kinsenas

A Philippine payroll engine and small web app. Type a salary and see SSS, PhilHealth, Pag-IBIG, withholding tax and take-home pay. Or run payroll for a tiny business and let employees see their payslips.

The point of this project is backend correctness: money as `Decimal`, government rates as versioned data with sources, payroll runs that can't double-pay, and an audit log for everything.

**Status:** Phase 1 (rate tables and golden fixtures). No calculation code yet. See [docs/PLAN.md](docs/PLAN.md).

## Run it

You need [uv](https://docs.astral.sh/uv/) and Docker.

```sh
uv sync                                   # install Python 3.12 and dependencies
uv run pytest                             # run the tests
uv run uvicorn kinsenas.main:app --reload # dev server on http://localhost:8000
cp .env.example .env                      # then set a real POSTGRES_PASSWORD
docker compose up --build                 # app + Postgres, like production
```

Then open http://localhost:8000/api/v1/healthz.

## Docs

- [Constitution](docs/CONSTITUTION.md): the rules every change follows
- [Spec](docs/SPEC.md): what v1 does
- [Plan](docs/PLAN.md): phases and progress
- [Study notes](docs/STUDY_NOTES.md): how the code works, in plain English

## Key decisions

Each entry: the decision, the alternative, and why. More are added as each phase lands.

- **Rates live in dated YAML files, not code.** Alternative: constants in Python. YAML means a rate change is a new file with a date, reviewed like data, and the old table stays for back-dated payroll.
- **The loader reads YAML numbers as `Decimal`.** Alternative: let YAML make floats and convert later. Converting a float later is too late: `0.15` is already slightly wrong by then.
- **Tests check the patterns of the official tables** (SSS steps, BIR bracket edges). Alternative: trust the transcription. A typo in a table is the most likely bug in a payroll engine, so it gets its own tests.
- **The old BIR table (2018 to 2022) is kept.** BIR's only official worked examples use it, so keeping it turns them into golden tests and also proves the date-based table selection works.

## What the AI got wrong

Real mistakes an AI coding agent made in this repo, caught in review, and how they were fixed. Only real ones.

- **Assumed every agency picks its table by pay date.** The first spec said so. The official documents disagree: SSS and PhilHealth use the contribution month ("applicable month"), only BIR uses the pay date. Caught while reading the sources in Phase 1; the spec and the rate files (`applies_by`) were fixed.
- **Assumed contributions for daily-rate workers use their actual monthly pay.** PhilHealth Circular 2020-0005 says daily-paid employees use a DOLE "Equivalent Monthly Rate" instead. Caught in Phase 1; logged as an open question before any engine code depends on it.
- **A commit swallowed files it didn't describe.** After running pre-commit on everything, all files were still staged, so the first "uv project" commit also contained the Docker and CI files. Caught by reading `git log --stat` before pushing; the local commits were redone.

## License

MIT. See [LICENSE](LICENSE).
