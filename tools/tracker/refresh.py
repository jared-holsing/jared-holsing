"""24-hour refresh guard and off-season skip for the tracker Action."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATE_PATH = ROOT / "refresh-state.json"
WINDOW = timedelta(hours=24)
IDLE_AFTER = timedelta(days=30)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def format_time(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_state(path: Path = STATE_PATH) -> dict:
    if not path.exists():
        return {"lastAttemptAt": None}
    return json.loads(path.read_text())


def write_state(path: Path, last_attempt_at: str) -> None:
    path.write_text(json.dumps({"lastAttemptAt": last_attempt_at}, indent=2) + "\n")


def attempt_is_recent(state: dict, now: datetime | None = None) -> bool:
    last = state.get("lastAttemptAt")
    if not last:
        return False
    current = now or utc_now()
    return current - parse_time(last) < WINDOW


def begin_refresh(path: Path = STATE_PATH, now: datetime | None = None) -> str:
    """Return skip or run. A run records lastAttemptAt before any API call."""
    current = now or utc_now()
    state = read_state(path)
    if attempt_is_recent(state, current):
        return "skip"
    write_state(path, format_time(current))
    return "run"


def season_is_idle(latest: dict | None, now: datetime | None = None) -> bool:
    if not latest or not latest.get("gamesThrough"):
        return False
    current = now or utc_now()
    through = datetime.fromisoformat(latest["gamesThrough"]).replace(tzinfo=timezone.utc)
    return current - through > IDLE_AFTER
