"""Independent résumé ranking from game scores."""

from __future__ import annotations

import math
from collections import defaultdict

import numpy as np

from .fetch import load_config


def _completed(game: dict) -> bool:
    return (
        game.get("status") == "final"
        and game.get("homePoints") is not None
        and game.get("awayPoints") is not None
    )


def d1_games(teams: list[dict], games: list[dict]) -> list[dict]:
    ids = {team["id"] for team in teams}
    return [
        game
        for game in games
        if _completed(game) and game["homeTeamId"] in ids and game["awayTeamId"] in ids
    ]


def fit_strength(teams: list[dict], games: list[dict], ridge: float, margin_cap: float) -> dict:
    ids = [team["id"] for team in teams]
    index = {team_id: i for i, team_id in enumerate(ids)}
    n = len(ids)
    rows = []
    targets = []
    for game in d1_games(teams, games):
        home = index[game["homeTeamId"]]
        away = index[game["awayTeamId"]]
        margin = float(game["homePoints"]) - float(game["awayPoints"])
        if margin > margin_cap:
            margin = margin_cap
        elif margin < -margin_cap:
            margin = -margin_cap
        row = np.zeros(n + 1)
        row[home] = 1.0
        row[away] = -1.0
        if not game.get("neutralSite"):
            row[n] = 1.0
        rows.append(row)
        targets.append(margin)
    strengths = {team_id: 0.0 for team_id in ids}
    home_edge = 0.0
    if not rows:
        return {"strength": strengths, "homeEdge": home_edge}
    design = np.vstack(rows)
    y = np.array(targets)
    gram = design.T @ design
    for i in range(n):
        gram[i, i] += ridge
    rhs = design.T @ y
    try:
        solution = np.linalg.solve(gram, rhs)
    except np.linalg.LinAlgError:
        solution = np.linalg.lstsq(gram, rhs, rcond=None)[0]
    for team_id, i in index.items():
        strengths[team_id] = float(solution[i])
    home_edge = float(solution[n])
    return {"strength": strengths, "homeEdge": home_edge}


def normal_cdf(value: float) -> float:
    return 0.5 * (1.0 + math.erf(value / math.sqrt(2.0)))


def rank(teams: list[dict], games: list[dict], config: dict | None = None) -> list[dict]:
    """Return [{teamId, rank, score, strength}] ordered by résumé rank."""
    config = config or load_config()
    fitted = fit_strength(
        teams,
        games,
        ridge=float(config["ridge"]),
        margin_cap=float(config["marginCap"]),
    )
    strength = fitted["strength"]
    home_edge = fitted["homeEdge"]
    sigma = float(config["sigma"])
    ordered_strength = sorted(strength.values(), reverse=True)
    bubble_index = min(int(config.get("bubbleStrengthRank", 45)), len(ordered_strength)) - 1
    bubble = ordered_strength[bubble_index] if ordered_strength else 0.0

    scores = defaultdict(float)
    games_played = defaultdict(int)
    by_id = {team["id"]: team for team in teams}
    for game in d1_games(teams, games):
        home_id = game["homeTeamId"]
        away_id = game["awayTeamId"]
        home_won = game["homePoints"] > game["awayPoints"]
        # Home team résumé
        site_home = 0.0 if game.get("neutralSite") else home_edge
        p_home = normal_cdf((bubble - strength[away_id] + site_home) / sigma)
        scores[home_id] += (1.0 if home_won else 0.0) - p_home
        games_played[home_id] += 1
        # Away team résumé
        site_away = 0.0 if game.get("neutralSite") else -home_edge
        p_away = normal_cdf((bubble - strength[home_id] + site_away) / sigma)
        scores[away_id] += (1.0 if not home_won else 0.0) - p_away
        games_played[away_id] += 1

    ranked = []
    for team in teams:
        ranked.append(
            {
                "teamId": team["id"],
                "name": team["name"],
                "score": float(scores[team["id"]]),
                "strength": float(strength[team["id"]]),
                "d1Games": int(games_played[team["id"]]),
            }
        )
    ranked.sort(key=lambda row: (-row["score"], -row["strength"], row["name"]))
    for i, row in enumerate(ranked, start=1):
        row["rank"] = i
    return ranked
