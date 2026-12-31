"""Tune ranking parameters on 2023-2025 and test once on 2026."""

from __future__ import annotations

import json
from difflib import get_close_matches
from pathlib import Path

from .fetch import getSeason, load_config
from .names import find_team, index_teams_by_name, names_match, normalize_name
from .rank import rank
from .season import games_for_ranking

ROOT = Path(__file__).resolve().parent
FIELDS_PATH = ROOT / "backtest" / "fields.json"
RESULT_PATH = ROOT / "backtest" / "result.json"

TUNE_SEASONS = (2023, 2024, 2025)
TEST_SEASON = 2026
RIDGE_GRID = (0.25, 0.5, 1.0, 2.0, 4.0, 8.0)
CAP_GRID = (12, 16, 20, 24, 30)
SIGMA_GRID = (8.0, 10.0, 11.0, 12.0, 14.0)


def load_fields() -> dict:
    return json.loads(FIELDS_PATH.read_text())


def closest_school_names(teams: list[dict], name: str, limit: int = 3) -> list[str]:
    schools = [team["name"] for team in teams]
    matches = get_close_matches(name, schools, n=limit, cutoff=0.4)
    if matches:
        return matches
    needle = normalize_name(name)
    scored = sorted(
        schools,
        key=lambda school: abs(len(normalize_name(school)) - len(needle)),
    )
    return [school for school in scored if needle[:4] and needle[:4] in normalize_name(school)][:limit]


def resolve_field_teams(teams: list[dict], names: list[str]) -> tuple[list[dict], list[str]]:
    index = index_teams_by_name(teams)
    found = []
    missing = []
    used = set()
    for name in names:
        team = find_team(index, name)
        if team is None:
            # Last-chance scan for punctuation differences.
            team = next((item for item in teams if names_match(item["name"], name) and item["id"] not in used), None)
        if team is None:
            missing.append(name)
        else:
            found.append(team)
            used.add(team["id"])
    return found, missing


def unmatched_report(season_payloads: dict[int, dict], fields: dict) -> dict:
    report = {}
    for season in (*TUNE_SEASONS, TEST_SEASON):
        field = fields["seasons"][str(season)]
        teams = season_payloads[season]["teams"]
        _auto, missing_auto = resolve_field_teams(teams, field["automatic"])
        _at_large, missing_at_large = resolve_field_teams(teams, field["atLarge"])
        missing = missing_auto + missing_at_large
        report[str(season)] = {
            "teamCount": len(teams),
            "gameCount": len(season_payloads[season]["games"]),
            "missingAutomatic": missing_auto,
            "missingAtLarge": missing_at_large,
            "suggestions": {name: closest_school_names(teams, name) for name in missing},
        }
    return report


def predict_at_large(teams: list[dict], rankings: list[dict], automatic_ids: set[str], spots: int) -> list[dict]:
    rank_by_id = {row["teamId"]: row["rank"] for row in rankings}
    remaining = [team for team in teams if team["id"] not in automatic_ids]
    remaining.sort(key=lambda team: (rank_by_id[team["id"]], team["name"]))
    return remaining[:spots]


def score_season(season: int, season_data: dict, field: dict, config: dict) -> dict:
    games = games_for_ranking(season_data["games"], selection_sunday=field["selectionSunday"])
    rankings = rank(season_data["teams"], games, config)
    auto_teams, missing_auto = resolve_field_teams(season_data["teams"], field["automatic"])
    actual_at_large, missing_at_large = resolve_field_teams(season_data["teams"], field["atLarge"])
    automatic_ids = {team["id"] for team in auto_teams}
    spots = len(field["atLarge"])
    predicted = predict_at_large(season_data["teams"], rankings, automatic_ids, spots)
    predicted_ids = {team["id"] for team in predicted}
    actual_ids = {team["id"] for team in actual_at_large}
    hits = sorted(team["name"] for team in actual_at_large if team["id"] in predicted_ids)
    misses = sorted(team["name"] for team in actual_at_large if team["id"] not in predicted_ids)
    false_in = sorted(team["name"] for team in predicted if team["id"] not in actual_ids)
    return {
        "season": season,
        "gamesUsed": len(games),
        "atLargeSpots": spots,
        "hits": len(hits),
        "hitNames": hits,
        "misses": misses,
        "falseIn": false_in,
        "missingAutomatic": missing_auto,
        "missingAtLarge": missing_at_large,
        "matchedAutomatic": len(auto_teams),
        "matchedAtLarge": len(actual_at_large),
    }


def tune(season_payloads: dict[int, dict], fields: dict) -> dict:
    best = None
    trials = []
    base = load_config()
    for ridge in RIDGE_GRID:
        for cap in CAP_GRID:
            for sigma in SIGMA_GRID:
                config = dict(base)
                config.update({"ridge": ridge, "marginCap": cap, "sigma": sigma})
                hits = 0
                season_hits = {}
                failed_match = False
                for season in TUNE_SEASONS:
                    result = score_season(season, season_payloads[season], fields["seasons"][str(season)], config)
                    season_hits[str(season)] = result["hits"]
                    hits += result["hits"]
                    if result["missingAutomatic"] or result["missingAtLarge"]:
                        failed_match = True
                trial = {
                    "ridge": ridge,
                    "marginCap": cap,
                    "sigma": sigma,
                    "hits": hits,
                    "seasonHits": season_hits,
                    "unmatched": failed_match,
                }
                trials.append(trial)
                if failed_match:
                    continue
                if best is None or hits > best["hits"] or (
                    hits == best["hits"]
                    and (ridge, cap, sigma) == (1.0, 20, 11.0)
                ):
                    best = trial
    if best is None:
        unmatched = [
            {
                "ridge": trial["ridge"],
                "marginCap": trial["marginCap"],
                "sigma": trial["sigma"],
                "unmatched": trial["unmatched"],
            }
            for trial in trials[:1]
        ]
        raise RuntimeError(
            "No tuning trial matched every historical team name. "
            + json.dumps(unmatched)
        )
    return {"best": best, "trials": trials}


def run_backtest() -> dict:
    fields = load_fields()
    payloads = {}
    for season in (*TUNE_SEASONS, TEST_SEASON):
        payloads[season] = getSeason(season)
    matches = unmatched_report(payloads, fields)
    if any(row["missingAutomatic"] or row["missingAtLarge"] for row in matches.values()):
        RESULT_PATH.write_text(json.dumps({"unmatched": matches}, indent=2) + "\n")
        raise RuntimeError("Historical team names did not match the API: " + json.dumps(matches))
    tuned = tune(payloads, fields)
    config = load_config()
    config.update(
        {
            "ridge": tuned["best"]["ridge"],
            "marginCap": tuned["best"]["marginCap"],
            "sigma": tuned["best"]["sigma"],
        }
    )
    test = score_season(TEST_SEASON, payloads[TEST_SEASON], fields["seasons"][str(TEST_SEASON)], config)
    report = {
        "tunedOn": list(TUNE_SEASONS),
        "testedOn": TEST_SEASON,
        "parameters": {
            "ridge": config["ridge"],
            "marginCap": config["marginCap"],
            "sigma": config["sigma"],
        },
        "tuneHits": tuned["best"]["hits"],
        "tuneSeasonHits": tuned["best"]["seasonHits"],
        "testHits": test["hits"],
        "testAtLargeSpots": test["atLargeSpots"],
        "testMisses": test["misses"],
        "testFalseIn": test["falseIn"],
        "testMissingAutomatic": test["missingAutomatic"],
        "testMissingAtLarge": test["missingAtLarge"],
        "passThreshold": 32,
        "passed": test["hits"] >= 32 and not test["missingAtLarge"] and not test["missingAutomatic"],
        "note": "2026 was not used for tuning.",
    }
    RESULT_PATH.write_text(json.dumps(report, indent=2) + "\n")
    # Persist tuned parameters into config only after the held-out test.
    live = load_config()
    live.update(report["parameters"])
    (ROOT / "config.json").write_text(json.dumps(live, indent=2) + "\n")
    return report
