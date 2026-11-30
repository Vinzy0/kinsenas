# Kinsenas v1 Spec

Status: approved by Vince. Updated as phases settle open points.

## 1. Scope

### In v1
- Take-home checker: public, no login.
- Tiny-business payroll: one owner account per business, employees, payroll runs, payslips.
- Monthly-rate and daily-rate workers.
- Employee shares of SSS, PhilHealth and Pag-IBIG.
- BIR withholding tax on compensation.
- Pay frequency per business: monthly or semi-monthly.
- Run flow: draft, review, approved, plus void.
- Roles: owner, employee.

### Not in v1
Overtime, holiday pay, night differential, 13th month pay, leaves, absences and tardiness for monthly-rate workers, allowances and other earnings (basic pay only), de minimis benefits, employer shares, automatic minimum wage detection, PDF payslips, email sending, actual payouts, AI features.

## 2. Definitions

- **Period**: the date range a run pays for. Monthly: the whole calendar month. Semi-monthly: cutoff 1 is days 1 to 15, cutoff 2 is day 16 to month end.
- **Gross pay**: basic pay for the period. Monthly-rate: the monthly rate (halved for each semi-monthly cutoff). Daily-rate: daily rate times days worked in the period.
- **Contributions**: employee shares of SSS, PhilHealth and Pag-IBIG.
- **Taxable compensation**: gross pay minus the contributions deducted in that period.
- **Withholding tax**: from the BIR table for the business's pay frequency, applied to taxable compensation.
- **Net pay**: gross pay minus contributions minus withholding tax.
- **MWE**: minimum wage earner. The owner flags these by hand. Their withholding tax is zero.

## 3. Calculation rules

1. All amounts are `Decimal`. Rounding happens only in `money.py`. No agency states a rule, so every final amount (each employee share and the withholding tax) is rounded half-up to the centavo. This is a documented assumption (rates/SOURCES.md, "Decisions").
2. Contributions are based on the employee's total gross pay for the calendar month. Exception: PhilHealth for a daily-rate worker uses the DOLE Estimated Equivalent Monthly Rate (daily rate x the employee's DOLE factor / 12), as PhilHealth Circular 2020-0005 IV.F requires.
3. Monthly businesses deduct contributions in the one monthly run.
4. Semi-monthly businesses deduct all of the month's contributions in cutoff 2. Cutoff 2 cannot be submitted until cutoff 1 of the same month is approved, because it needs cutoff 1's gross.
5. Withholding tax is computed every run, using the table column that matches the pay frequency.
6. If a deduction would push net pay below zero, the run cannot be submitted and the owner sees which employee and why. (Rare in v1, but it is an invariant, not a silent clamp.)

### Which date picks the table (confirmed in Phase 1, see rates/SOURCES.md)
- SSS and PhilHealth: the **contribution month** (their documents say "applicable month"). The engine passes the first day of that month.
- BIR: the **pay date** ("compensation paid starting January 1, 2023").
- Pag-IBIG: the **contribution month** (Circular 460 F: "contributions for the period").

Each rate file records this in its `applies_by` field.

### Rate table shapes (confirmed in Phase 1)
- SSS: a bracket table mapping compensation ranges to a monthly salary credit and an employee share, split into regular SS and MPF.
- PhilHealth: a premium rate on monthly basic salary with a floor and a ceiling, shared equally by employee and employer.
- Pag-IBIG: 1% of fund salary up to 1,500, 2% above, with fund salary capped at 10,000.
- BIR: graduated withholding table per pay frequency: a fixed amount plus a percentage of the excess over a bracket floor.


The loader validates each file against a Pydantic schema per agency. A malformed file fails at startup, not at payday.

## 4. User stories and acceptance criteria

### US1. Check take-home pay (public)
As a worker, I enter my pay and see my deductions and net pay.

- Input: either a monthly salary, or a daily rate plus days worked this month and a DOLE factor (default 313). Optional: date (defaults to today), MWE flag.
- Output: gross, SSS, PhilHealth, Pag-IBIG, taxable compensation, withholding tax, net, and which rate table version each number came from.
- AC1: For every official worked example in `tests/golden/`, the checker returns exactly the official figures.
- AC2: A negative, zero or non-numeric salary returns 422 with a clear message.
- AC3: A date with no rate table in effect returns 422 naming the agency that has no table for that date.
- AC4: No login, no data stored.

### US2. Owner signs up
- Input: email, password, business name, pay frequency.
- AC1: Creates one user (role owner) and one business. Password stored as Argon2 hash only.
- AC2: Duplicate email returns 409.
- AC3: Signup and login are rate limited per IP. Over the limit returns 429.

### US3. Owner manages employees
- Fields: full name, pay type (monthly or daily), rate, DOLE factor (daily-rate only: 395, 313, 305, 261 or 253; default 313), MWE flag, hire date, active flag.
- AC1: Owner can create, list, view and edit employees in their own business only.
- AC2: Editing an employee never changes payslips that are already approved.
- AC3: Every create and edit writes an audit entry with before and after values.

### US4. Owner invites an employee
- AC1: Owner gets a one-time invite link. The token is stored hashed and expires after 7 days.
- AC2: The employee opens the link, sets a password, and gets an employee account linked to that employee record.
- AC3: A used or expired link returns 410.

### US5. Owner runs payroll
- AC1: Owner creates a run for a period and pay date. Sending the same request twice with the same `Idempotency-Key` header returns the same run, not a second one.
- AC2: Creating a second active run for the same business and period returns 409, even with a different key. The database enforces this.
- AC3: In draft, the owner enters days worked for daily-rate employees. Monthly-rate employees need no input.
- AC4: Submit moves draft to review. The engine computes one payslip per active employee and stores the rate table versions used.
- AC5: The owner can send a run in review back to draft to fix inputs. Its draft payslips are discarded and recomputed on the next submit.
- AC6: Approve moves review to approved. Approving an already approved run returns the same run and creates nothing.
- AC7: Invalid transitions (for example, approving a draft) return 409.
- AC8: Each transition writes an audit entry.

### US6. Owner voids a run
- AC1: Only approved runs can be voided, and a reason is required.
- AC2: A voided run's payslips stay in the database, marked void, and disappear from the employee's list.
- AC3: After voiding, the owner can create a new run for the same period.
- AC4: Cutoff 1 can't be voided while the same month's cutoff 2 exists (its contributions depend on cutoff 1).

### US7. Employee views payslips
- AC1: An employee sees only their own payslips from approved, non-voided runs.
- AC2: Asking for another employee's payslip returns 404, not 403, so IDs cannot be probed.

### US8. Owner views the audit log
- AC1: Owner sees the audit log for their business, newest first, paginated.
- AC2: There is no endpoint to edit or delete audit entries.

## 5. Data model

All money columns are `NUMERIC(12,2)`. Rate columns use the precision their source needs. All tables have `created_at`.

| Table | Key columns | Constraints |
|---|---|---|
| `businesses` | id, name, pay_frequency (`monthly`, `semi_monthly`) | |
| `users` | id, email, password_hash, role (`owner`, `employee`), business_id, employee_id (null for owners), is_active | email unique |
| `refresh_tokens` | id, user_id, token_hash, expires_at, revoked_at, replaced_by | token_hash unique |
| `employees` | id, business_id, full_name, pay_type (`monthly`, `daily`), rate, emr_days, is_mwe, hired_on, is_active | rate > 0 |
| `invites` | id, employee_id, token_hash, expires_at, used_at | token_hash unique |
| `payroll_runs` | id, business_id, period_start, period_end, cutoff (null, 1, 2), pay_date, status (`draft`, `review`, `approved`, `voided`), idempotency_key, created_by, approved_by, approved_at, voided_by, voided_at, void_reason | unique (business_id, idempotency_key); partial unique (business_id, period_start, period_end) where status != `voided` |
| `run_inputs` | id, run_id, employee_id, days_worked | unique (run_id, employee_id); days_worked >= 0 |
| `payslips` | id, run_id, employee_id, snapshot (full_name, pay_type, rate, days_worked), gross, sss, philhealth, pagibig, taxable, withholding_tax, net, rate_versions (JSON) | unique (run_id, employee_id) |
| `audit_log` | id, business_id, actor_user_id, action, entity_type, entity_id, before (JSON), after (JSON), at | append-only, enforced by a trigger |

## 6. API (v1, JSON, prefix `/api/v1`)

| Method and path | Role | Purpose |
|---|---|---|
| `GET /healthz` | public | liveness, checks DB |
| `GET /me` | any | who am I: role, business, employee link |
| `POST /checker/take-home` | public | US1 |
| `POST /auth/signup` | public | US2 |
| `POST /auth/login` | public | returns access token, sets refresh cookie |
| `POST /auth/refresh` | public (cookie) | rotates refresh token |
| `POST /auth/logout` | any | revokes refresh token |
| `POST /invites/{token}/accept` | public | US4 |
| `GET, POST /employees` | owner | US3 |
| `GET, PATCH /employees/{id}` | owner | US3 |
| `POST /employees/{id}/invite` | owner | US4 |
| `GET, POST /runs` | owner | US5 (POST takes `Idempotency-Key`) |
| `GET /runs/{id}` | owner | run with payslips |
| `PUT /runs/{id}/inputs` | owner | days worked, draft only |
| `POST /runs/{id}/submit` | owner | draft to review |
| `POST /runs/{id}/return-to-draft` | owner | review to draft |
| `POST /runs/{id}/approve` | owner | review to approved |
| `POST /runs/{id}/void` | owner | approved to voided |
| `GET /me/payslips` | employee | US7 |
| `GET /me/payslips/{id}` | employee | US7 |
| `GET /audit` | owner | US8 |

## 7. Errors

All errors return `{"error": {"code": "...", "message": "..."}}`.

| Status | When |
|---|---|
| 401 | missing or expired token |
| 403 | wrong role for the route |
| 404 | not found, or belongs to another business or employee |
| 409 | duplicate email, duplicate active run, invalid state transition, cutoff 2 before cutoff 1 is approved |
| 410 | invite used or expired |
| 422 | invalid input, no rate table for the date, net pay would go negative |
| 429 | rate limited |

## 8. Decisions taken by default (Vince can override)

| Decision | Choice | Why |
|---|---|---|
| Pay frequency | monthly or semi-monthly per business | semi-monthly is the PH norm |
| Semi-monthly contributions | all in cutoff 2, on the month's total | daily-rate gross is unknown until the month ends |
| Checker for daily-rate | daily rate plus days worked, plus a DOLE factor for PhilHealth | PhilHealth's rule needs the factor |
| DOLE factor default | 313 (6-day week) | the most common arrangement |
| Rounding | half-up to the centavo on each final amount | no agency states a rule |
| Monthly-rate absences | not handled | out of scope |
| Hired mid-period | paid the full period | no proration in v1 (out of scope like absences) |
| Leaving mid-month (semi-monthly) | deactivate the employee only after cutoff 2 | cutoff 2 deducts the month's contributions; final-pay rules are out of scope |
| Pay type change | not allowed after creation | past payslips and the DOLE factor depend on it |
| MWE | manual flag per employee | regional wage orders are a v2 job |
| Employer shares | not shown | kickoff scope |
| Signup | open, rate limited | recruiters can try it |
| Employee onboarding | copyable invite link | no paid mail service |
| Mistakes after approval | void with reason, then re-run | realistic and fully audited |
| Payslip format | on screen only | PDF adds a heavy dependency |
| Web UI | React with Vite | same JSON API as the future Flutter app |

## 9. Known tradeoffs and open points

- **Semi-monthly tax skew.** Because contributions come out only in cutoff 2, cutoff 1's taxable pay is higher and cutoff 2's is lower. Total withholding for the month can differ slightly from a monthly payer's. Year-end annualization (out of scope) would fix this. Phase 1 checks whether BIR guidance prefers a different method.
- **Rounding** is our assumption, not an agency rule (section 3, rule 1).
