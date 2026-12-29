# Task 4: Validate dashboard (Simulated energy monitoring)

All data is **synthetic**. No real devices, accounts or production systems are used.

![Stale readings demo](evidence/dashboard-stale.png)

## What is checked (Dashboard QA)
1. **Displayed vs source:** `src/qa.py` reads the values from `dashboard.html` and compares them with its own
   calculation from the source CSV: accepted and rejected counts, average, peak, per-sensor values, bar labels,
   latest 10 rows and rejected line numbers (57 checks on the practice data).
2. **Stale readings:** a sensor is STALE when its last valid reading is more than 8 hours older than the "as of" time.

## Workflow
source CSV -> `src/dashboard.py` (Task 1 pipeline + freshness table) -> `output/dashboard.html`
-> `src/qa.py` -> `output/qa-comparison.csv`

## Tools
Python 3 standard library; tested on Python 3.13. Screenshots taken with Playwright.

## How to run (from this folder; use `python3` on Mac/Linux)
    python src/dashboard.py
    python src/qa.py data/practice-data.csv output/dashboard.html
    python tests/run_tests.py
Stale demo: `python src/dashboard.py --as-of 2026-01-08T23:00:00Z --out output/stale-demo`

## Assumptions and decisions
- 8 hours is used because each sensor in the practice data reports every 8 hours. It is my assumption.
- Exactly 8 hours is still FRESH.
- "As of" defaults to the newest timestamp in the data, not the computer clock, because the data is fictional and results must repeat.
- Averages are shown with 1 decimal, so they are compared with a tolerance of 0.05 W. Other numbers must match exactly.
- The QA script does not import the pipeline code, so a calculation error there is not copied into the check.
- Missing or invalid rows are not filled in; they appear under rejected rows.

## Validation
`evidence/validation-results.csv` and `evidence/*.log`. T05 changes one displayed value on purpose to show that the QA finds it.
Files in `tests/inputs/` are synthetic test examples.

## Limitations
- QA checks the values in the HTML, not the visual layout or bar widths.
- The dashboard is a static file, so freshness updates only when it is generated again.
- With the default "as of" time, a failure of all sensors at once is not noticed; pass `--as-of` with the current time.
