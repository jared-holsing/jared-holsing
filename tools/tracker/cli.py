"""Command line for the tracker pipeline."""

from __future__ import annotations

import argparse
import json
import sys

from .refresh import begin_refresh, season_is_idle
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
LATEST_PATH = REPO / "ncaa_tournament" / "data" / "latest.json"
OVERRIDES_PATH = ROOT / "overrides.json"


def cmd_inspect(args) -> int:
    from .fetch import inspect_sample

    sample = inspect_sample(args.season)
    json.dump(sample, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


def cmd_backtest(_args) -> int:
    from .backtest import run_backtest

    report = run_backtest()
    json.dump(report, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0 if report["passed"] else 2


def cmd_build(args) -> int:
    from .fetch import getSeason, load_config
    from .season import build_latest
    from .validate import publish_if_valid, validate_latest

    config = load_config()
    overrides = json.loads(OVERRIDES_PATH.read_text())
    season_data = getSeason(args.season or config["season"])
    previous = json.loads(LATEST_PATH.read_text()) if LATEST_PATH.exists() else None
    payload = build_latest(season_data, overrides, config, previous)
    if args.dry_run:
        validate_latest(payload, config, previous)
        json.dump({"ok": True, "teams": len(payload["teams"]), "gamesThrough": payload["gamesThrough"]}, sys.stdout)
        sys.stdout.write("\n")
        return 0
    publish_if_valid(LATEST_PATH, payload, config)
    print(f"Wrote {LATEST_PATH}")
    return 0


def cmd_refresh_guard(_args) -> int:
    print(begin_refresh())
    return 0


def cmd_refresh_build(args) -> int:
    previous = json.loads(LATEST_PATH.read_text()) if LATEST_PATH.exists() else None
    if season_is_idle(previous):
        print("Off-season: keeping the final data.")
        return 0
    return cmd_build(args)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Tournament tracker pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    inspect = sub.add_parser("inspect", help="Confirm live API field names")
    inspect.add_argument("--season", type=int, default=2027)
    inspect.set_defaults(func=cmd_inspect)

    backtest = sub.add_parser("backtest", help="Tune on 2023-2025 and test on 2026")
    backtest.set_defaults(func=cmd_backtest)

    build = sub.add_parser("build", help="Build latest.json from the current season")
    build.add_argument("--season", type=int)
    build.add_argument("--dry-run", action="store_true")
    build.set_defaults(func=cmd_build)

    guard = sub.add_parser("refresh-guard", help="Apply the 24-hour refresh guard")
    guard.set_defaults(func=cmd_refresh_guard)

    refresh_build = sub.add_parser("refresh-build", help="Build latest.json unless the season is idle")
    refresh_build.add_argument("--season", type=int)
    refresh_build.add_argument("--dry-run", action="store_true")
    refresh_build.set_defaults(func=cmd_refresh_build)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:
        from .fetch import FetchError
        from .validate import ValidationError

        if isinstance(exc, (FetchError, ValidationError, RuntimeError)):
            print(str(exc), file=sys.stderr)
            return 1
        raise
