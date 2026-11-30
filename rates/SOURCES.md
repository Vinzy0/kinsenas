# Rate sources

Every number in `rates/` comes from the official documents below. Nothing is from memory or from third-party sites.
Checked on 2026-11-30. "SHA-256" is the first 16 characters of the downloaded file's hash, so anyone can tell if a document was later changed.

## SSS

| | |
|---|---|
| Document | SSS Circular No. 2024-006, "Schedule of SSS Contributions Effective January 2025" (signed 19 Dec 2024) |
| URL | https://www.sss.gov.ph/wp-content/uploads/2024/12/CI-2024-006-Publication.pdf |
| SHA-256 | `5edda2ad4cc3c745` |
| Effective | "the applicable month of January 2025" |
| File | `sss/2025-01-01.yaml` |
| Which date | **Contribution month** (the circular says "applicable month") |
| Rounding | None needed. The table prints every amount to the centavo. |
| Still current? | Yes. The SSS circulars page lists 2025-001 to 2025-011 and 2026-001 to 2026-005; none changes contributions. 2026-002 (Pension Reform Program, 20 Apr 2026, SHA-256 `00a8567009e84786`) only raises pensions. |

Notes:
- The table is a scanned image. Its rows follow a fixed pattern (500-peso steps, employee share = 5% of the salary credit), so the YAML rows were generated from that pattern and then checked against the scan. `tests/test_rates.py` re-checks the pattern on every run.
- Only employee columns are transcribed. Employer and EC columns are out of scope for v1.
- Section II.B: salary credit above 20,000 up to 35,000 goes to the MPF (Mandatory Provident Fund), which is why each row has a regular SS part and an MPF part.

## PhilHealth

| | |
|---|---|
| Document | PhilHealth Circular No. 2020-0005, "Premium Contribution Schedule in the NHIP Pursuant to R.A. No. 11223 (Revision 1)" (signed 19 Feb 2020) |
| URL | https://www.philhealth.gov.ph/circulars/2020/circ2020-0005.pdf |
| SHA-256 | `07291955888fc00a` |
| Confirmed by | Advisory No. 2025-0002, "Premium Contribution for All Direct Contributors for CY 2025": https://www.philhealth.gov.ph/advisories/2025/PA2025-0002.pdf (`f760befe41609171`) |
| | Advisory No. 2026-0042, "Reimbursement Claims Abroad and Premium Contributions" (21 Jul 2026), restates 5.0% "effective January 2025": https://www.philhealth.gov.ph/advisories/2026/PA2026-0042.pdf (`e67dc44c884f2b94`) |
| Effective | Table row "2024 to 2025": 5.00%, floor 10,000, ceiling 100,000 |
| File | `philhealth/2024-01-01.yaml` |
| Which date | **Contribution month** (Section V.A: "effective the applicable month") |
| Rounding | **Not stated.** See open question 3. |

Notes:
- V.B: premium is "computed straight based on the monthly basic salary ... equally shared between the employee and employer."
- V.C: below the floor, compute on the floor. Above the ceiling, compute on the ceiling.
- IV.F: Monthly Basic Salary excludes deductions for absences, tardiness and leave without pay. **For daily-paid employees it is the "estimated Equivalent Monthly Rate (EMR)" per the DOLE Handbook on Workers' Statutory Monetary Benefits.** See open question 2.
- No 2026 document sets a different floor or ceiling. The 2026 advisory's illustration (100,000 gives 5,000) matches the 2025 figures, so the 2024 table is treated as still in force.

## BIR withholding tax

| | |
|---|---|
| Document | Revenue Regulations No. 11-2018, Annex "E", "Revised Withholding Tax Table, Effective January 1, 2023 and onwards" |
| URL | https://bir-cdn.bir.gov.ph/local/pdf/Annex%20E%20RR%2011-2018.pdf |
| SHA-256 | `ed7543231b936e5a` |
| File | `bir/2023-01-01.yaml` |
| Also | Annex "D" (2018 to 2022): https://bir-cdn.bir.gov.ph/local/pdf/Annex%20D%20RR%2011-2018.pdf (`e03288d7ae817c48`), file `bir/2018-01-01.yaml` |
| Rules text | RR 11-2018: https://bir-cdn.bir.gov.ph/local/pdf/RR%20No.%2011-2018.pdf (`ac605c3b591c9f9c`) |
| Which date | **Pay date.** RR 11-2018: Annex E applies to "compensation paid starting January 1, 2023". |
| Rounding | **Not stated.** See open question 4. |

Notes:
- Step 1 (page 27): taxable compensation is "excluding non-taxable benefits and mandatory contributions", so tax is computed after SSS, PhilHealth and Pag-IBIG are subtracted.
- Step 4: tax = predetermined tax + rate x (compensation - minimum of the range). The YAML stores this as `base_tax`, `rate`, `over`.
- Annex E is continuous: at each bracket edge both formulas give the same tax. `tests/test_rates.py` checks this, which catches transcription typos.
- Annex E contains a typo in the daily column ("P 6,034.00.30"). The daily table is not used in v1, so it is not transcribed.
- RR 11-2018 pages 22 to 23, exclusion item (13): minimum wage earners' statutory minimum wage is exempt. v1 uses a manual MWE flag (SPEC section 8).

Official worked examples (pages 28 to 29), all using Annex D:
- Illustration 6 (daily) and 7 (weekly): not used, because v1 has no daily or weekly payroll.
- **Illustration 8 (semi-monthly, 15,500 gives 1,016.60): golden test.**
- Illustration 9 (monthly with supplemental pay): **not used.** It contradicts itself: the text says 103,833 and 43,659.89, the worked table says 103,333 and 41,833.23. It also uses supplemental pay, which v1 does not support.

## Pag-IBIG

| | |
|---|---|
| Document | Pag-IBIG Fund Circular No. 460, "Guidelines on the Pag-IBIG Fund's Implementation of Increase in the Maximum Fund Salary (MFS) Effective February 2024" (signed 15 Jan 2024) |
| URL | https://www.pagibigfund.gov.ph/documents/Circular%20No.%20460%20-%20Guidelines%20on%20the%20Pag-IBIG%20Fund's%20Implementation%20of%20Increase%20in%20the%20MFS%20Effective%20February%202024.pdf |
| SHA-256 | `53e48d5d8025b70d` |
| How fetched | The site serves a reCAPTCHA page to scripts. Downloaded on 2026-12-01 through a real browser (no challenge was shown or solved). |
| Effective | Section F: "contributions for the period effective February 2024 onwards" |
| File | `pagibig/2024-02-01.yaml` |
| Which date | **Contribution month** (section F: "for the period") |
| Rounding | **Not stated.** Same assumption as PhilHealth and BIR: half-up to the centavo. |
| Still current? | Yes, as far as can be checked. DBM Circular Letter No. 2024-2 (1 Feb 2024), https://www.dbm.gov.ph/wp-content/uploads/Issuances/2024/Circular-Letter/CIRCULAR-LETTER-NO-2024-2-DATED-FEBRUARY-01-2024.pdf (`8e105c3f072a8e49`), restates the same rates. No later circular changing them was found. |

Notes:
- Section C: employee 1.0% for a fund salary of P1,500 and below, 2.0% above. Fund salary is capped at P10,000, so the most an employee pays is P200 a month.
- "Fund Salary" is basic salary plus other allowances. v1 pays basic pay only, so fund salary = the month's gross.
- The circular has no worked examples. `tests/golden/pagibig.yaml` uses `kind: rule_derived` (computed by hand from the rule) so nobody mistakes them for official answers.

## DOLE: Estimated Equivalent Monthly Rate (for PhilHealth)

| | |
|---|---|
| Document | DOLE Bureau of Working Conditions, "Handbook on Workers' Statutory Monetary Benefits", 2024 Edition, section E (pages 9 to 11) |
| URL | https://bwc.dole.gov.ph/wp-content/uploads/2024/10/Workers-Statutory-Monetary-Benefits-Handbook-2024-Edition.pdf |
| SHA-256 | `30114de4a7862244` |
| How fetched | The site blocks scripts (Cloudflare). Downloaded on 2026-12-01 through a real browser. |

PhilHealth Circular 2020-0005 IV.F says a daily-paid employee's monthly basic salary is the "Equivalent Monthly Rate" from this handbook. Section E gives EEMR = daily rate x factor / 12, with these factors for daily-paid workers:
- **395**: works every day, including rest days and holidays
- **313**: 6-day week, not paid on rest days (305 if the 8 special days are not paid)
- **261**: 5-day week, not paid on Saturdays and Sundays (253 if the 8 special days are not paid)

The handbook calls these "suggestions ... without prejudice to existing company policies". Kinsenas lets the owner pick one per daily-rate employee and defaults to 313, the common 6-day week.

## Decisions (answered by Vince on 2026-12-01)

1. Pag-IBIG: fetched through a real browser, see above.
2. PhilHealth for daily-rate workers: follow the circular. Basic salary = daily rate x DOLE factor / 12.
3. PhilHealth, Pag-IBIG rounding: round the employee share half-up to the centavo. None of the agencies states a rule, so this is our documented assumption.
4. BIR rounding: round the final withholding tax half-up to the centavo. Same reason.
