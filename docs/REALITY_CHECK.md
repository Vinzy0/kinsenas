# Reality check

Public payslip examples and calculators, compared with Kinsenas. These are **not** a source of truth (the official tables in `rates/` are). They show whether our numbers match what people see in real life, and every difference must be explained.

The "Kinsenas" column is filled in Phase 2, once the engine exists.

## Case 1: ph.talent.com, PHP 25,000 monthly

Source: https://ph.talent.com/tax-calculator/Philippines-25000 ("Income Tax Calculator for a ₱25,000 Salary in Philippines - 2026"), fetched 2026-11-30.

| Line | talent.com | Kinsenas | Difference explained |
|---|---|---|---|
| Gross | 25,000 | | |
| SSS (employee) | 957 | | |
| PhilHealth (employee) | 1,650 | | |
| Pag-IBIG (employee) | 500 | | |
| Withholding tax | not shown | | |
| Net | 21,893 | | |

Things that already look wrong, before any code:
- PhilHealth 1,650 is above even the **total** premium for 25,000 under PhilHealth Circular 2020-0005 (5% of 25,000 = 1,250, split 50/50 between employee and employer).
- SSS 957 matches no employee amount in SSS Circular 2024-006 (amounts there move in 25-peso steps).
- The page's own FAQ calls the same figures "per year", so its pay period is unclear.

## Case 2: a real payslip (optional, from Vince)

A real payslip (yours or a family member's, with names and IDs removed) would be the best reality check. If you have one, add the gross and each deduction here. Never commit the original document.

## Not used

- philippinego.com "Philippine Salary Calculator (Updated 2026)": could not be fetched (DNS error), so its numbers are not recorded.
