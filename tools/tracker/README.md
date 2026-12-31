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

The refresh Action is `.github/workflows/refresh-tracker.yml`. It runs only on `workflow_dispatch`. The first step reads `refresh-state.json`. If `lastAttemptAt` is under 24 hours old, the job exits before any API call. A started attempt records `lastAttemptAt` even if a later step fails. If no Division I games have been played in 30 days, the Action keeps the final data and skips the fetch.

The Cloudflare Worker in `worker/` starts that Action. Setup steps are in `worker/README.md`.
