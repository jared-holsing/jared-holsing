"""Refuse to publish a derived file that fails the live-data checks."""

from __future__ import annotations

import json
import re
from pathlib import Path

SECRET_PATTERNS = [
    re.compile(r"CBBD_API_KEY", re.I),
    re.compile(r"Bearer\s+[A-Za-z0-9_\-\.]{12,}"),
    re.compile(r"GITHUB_DISPATCH_TOKEN", re.I),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
]
RAW_HINTS = ("homeTeamEloStart", "awayTeamEloStart", "homePeriodPoints", "sourceId")


class ValidationError(ValueError):
    pass


def _contains_secret_or_raw(payload) -> str | None:
    text = json.dumps(payload)
    for pattern in SECRET_PATTERNS:
        if pattern.search(text):
            return "secret"
    for hint in RAW_HINTS:
        if hint in text:
            return "raw"
    return None


def validate_latest(payload: dict, config: dict, previous: dict | None = None) -> None:
    teams = payload.get("teams") or []
    conferences = payload.get("conferences") or []
    min_teams = int(config.get("minTeams", 350))
    max_teams = int(config.get("maxTeams", 380))
    if not (min_teams <= len(teams) <= max_teams):
        raise ValidationError(f"Team count {len(teams)} is outside {min_teams}-{max_teams}.")
    if any(not team.get("conferenceId") for team in teams):
        raise ValidationError("Every team must have a conference.")
    ranks = [team.get("rank") for team in teams]
    if sorted(ranks) != list(range(1, len(teams) + 1)):
        raise ValidationError("Ranks must be unique and run from 1 to the number of teams.")
    field_size = int(payload.get("fieldSize") or config["fieldSize"])
    field = [team for team in teams if team.get("status") in {"clinched", "leader", "atLarge"}]
    if len(field) != field_size:
        raise ValidationError(f"Projected field has {len(field)} teams, expected {field_size}.")
    aq = [team for team in teams if team.get("status") in {"clinched", "leader"}]
    conference_ids = {conf["id"] for conf in conferences}
    aq_conferences = [team.get("conferenceId") for team in aq]
    if len(aq) != len(conference_ids) or set(aq_conferences) != conference_ids:
        raise ValidationError("The field must include one automatic bid per conference.")
    if previous and previous.get("gamesThrough") and payload.get("gamesThrough"):
        if payload["gamesThrough"] < previous["gamesThrough"]:
            raise ValidationError("gamesThrough is earlier than in the live file.")
    leak = _contains_secret_or_raw(payload)
    if leak == "secret":
        raise ValidationError("Refusing to publish a file that contains a secret.")
    if leak == "raw":
        raise ValidationError("Refusing to publish a file that contains a raw API response.")


def publish_if_valid(path: Path, payload: dict, config: dict) -> None:
    previous = json.loads(path.read_text()) if path.exists() else None
    validate_latest(payload, config, previous)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, separators=(",", ":")) + "\n")
    tmp.replace(path)
