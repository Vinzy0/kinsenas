# Reality check

Public payslip examples and calculators, compared with Kinsenas. These are **not** a source of truth (the official tables in `rates/` are). They show whether our numbers match what people see in real life, and every difference must be explained.

Kinsenas figures below come from `POST /api/v1/checker/take-home` with the date 2026-11-30.

## Case 1: ph.talent.com, PHP 25,000 monthly

Source: https://ph.talent.com/tax-calculator/Philippines-25000 ("Income Tax Calculator for a ₱25,000 Salary in Philippines - 2026"), fetched 2026-11-30.

| Line | talent.com | Kinsenas | Difference explained |
|---|---|---|---|
| Gross | 25,000 | 25,000.00 | same |
| SSS (employee) | 957 | 1,250.00 | SSS CI 2024-006 row 24,750 to 25,249.99 (MSC 25,000) prints 1,250.00. talent.com's figure matches no row. |
| PhilHealth (employee) | 1,650 | 625.00 | 5% of 25,000 = 1,250 total, employee half = 625. talent.com shows more than the whole premium. |
| Pag-IBIG (employee) | 500 | 200.00 | Circular 460 caps fund salary at 10,000, so 2% gives at most 200. 500 would need a 25,000 fund salary, which the cap forbids. |
| Withholding tax | not shown | 313.80 | Annex E: 15% of (22,925 - 20,833) |
| Net | 21,893 | 22,611.20 | follows from the lines above |

Verdict: talent.com is wrong on every deduction it shows. Kinsenas follows the official tables, and the other public pages below agree with Kinsenas.

Things that already look wrong, before any code:
- PhilHealth 1,650 is above even the **total** premium for 25,000 under PhilHealth Circular 2020-0005 (5% of 25,000 = 1,250, split 50/50 between employee and employer).
- SSS 957 matches no employee amount in SSS Circular 2024-006 (amounts there move in 25-peso steps).
- The page's own FAQ calls the same figures "per year", so its pay period is unclear.

## Case 2: other public pages (contributions only)

Read on 2026-12-01. None of them shows withholding tax or net pay, so only contributions can be compared.

| Page (as dated on the page) | What it prints | Kinsenas |
|---|---|---|
| kamiworkforce.com, SSS/PhilHealth/Pag-IBIG tables 2026 (May 2026) | SSS 24,750 to 25,249.99: employee 1,250. PhilHealth 20,000: 500; 30,000: 750. Pag-IBIG above 10,000: 200 | 1,250.00; 500.00; 750.00; 200.00. All match. |
| pesohub.ph, Pag-IBIG table (Oct 2026) | 1,500: 15; 3,000: 60; 10,000: 200; 25,000: 200 | 15.00; 60.00; 200.00; 200.00. All match. |
| salaryph.pages.dev, Pag-IBIG 2026 (Jun 2026) | 1,000: 10; 1,500: 15; 5,000: 100; 8,000: 160; 10,000+: 200 | All match. |
| sweldoph.com, Pag-IBIG guide (Nov 2026) | 1,000: 10; 1,500: 15; 5,000: 100; 10,000: 200; 30,000: 200; 100,000: 200 | All match. |

## Case 3: a real payslip (optional, from Vince)

A real payslip (yours or a family member's, with names and IDs removed) would be the best reality check. If you have one, add the gross and each deduction here. Never commit the original document.

## Not used

- philippinego.com "Philippine Salary Calculator (Updated 2026)": could not be fetched (DNS error), so its numbers are not recorded.
