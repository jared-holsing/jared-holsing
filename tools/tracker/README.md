# Tournament tracker pipeline

Python tools that fetch CollegeBasketballData.com results, compute Résumé rank, and write the derived `tournament-tracker/data/latest.json` file.

Raw API responses stay in `tools/tracker/cache/`, which is gitignored. Do not commit that folder.

## Setup

```bash
export CBBD_API_KEY=...   # never commit this value
python3 -m pip install numpy
```

## Commands

From the repository root:

```bash
PYTHONPATH=. python3 -m tools.tracker inspect --season 2027
PYTHONPATH=. python3 -m tools.tracker backtest
PYTHONPATH=. python3 -m unittest discover -s tools/tracker/tests -v
```

`backtest` tunes ridge, margin cap, and sigma on the 2023, 2024, and 2025 seasons, then tests once on 2026. The held-out 2026 run matched 35 of 37 at-large teams. Misses: SMU and Texas.
