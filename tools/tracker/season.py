"""Helpers for records, dates, and building the derived latest.json file."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .names import find_team, index_teams_by_name
from .project import project, resolve_ineligible
from .rank import d1_games, rank

EASTERN = ZoneInfo("America/New_York")


def parse_start(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def eastern_date(value: str) -> str:
    return parse_start(value).astimezone(EASTERN).date().isoformat()


def before_selection_sunday(game: dict, sunday: str) -> bool:
    # Include games that tip before 6 p.m. Eastern on Selection Sunday, when the
    # field is announced. NCAA tournament games are excluded separately.
    cutoff = datetime.fromisoformat(sunday + "T18:00:00").replace(tzinfo=EASTERN)
    return parse_start(game["startDate"]).astimezone(EASTERN) < cutoff


def is_ncaa_tournament_game(game: dict) -> bool:
    tournament = (game.get("tournament") or "").lower()
    notes = tournament
    return "ncaa" in notes and "tournament" in notes or tournament in {"ncaa", "ncaa tournament"}


def games_for_ranking(games: list[dict], through: str | None = None, selection_sunday: str | None = None) -> list[dict]:
    selected = []
    for game in games:
        if is_ncaa_tournament_game(game):
            continue
        if selection_sunday and not before_selection_sunday(game, selection_sunday):
            continue
        if through and eastern_date(game["startDate"]) > through:
            continue
        selected.append(game)
    return selected


def _site_for(team_id: str, game: dict) -> str:
    if game.get("neutralSite"):
        return "neutral"
    return "home" if game["homeTeamId"] == team_id else "away"


def team_results(team_id: str, games: list[dict], teams_by_id: dict[str, dict]) -> dict:
    played = []
    upcoming = []
    for game in games:
        if team_id not in {game["homeTeamId"], game["awayTeamId"]}:
            continue
        if game.get("status") == "final" and game.get("homePoints") is not None:
            played.append(game)
        elif game.get("status") in {"scheduled", "in_progress"}:
            upcoming.append(game)
    played.sort(key=lambda game: game["startDate"])
    upcoming.sort(key=lambda game: game["startDate"])

    wins = losses = conf_wins = conf_losses = 0
    last_five = []
    for game in played:
        home = game["homeTeamId"] == team_id
        team_pts = game["homePoints"] if home else game["awayPoints"]
        opp_pts = game["awayPoints"] if home else game["homePoints"]
        won = team_pts > opp_pts
        wins += int(won)
        losses += int(not won)
        last_five.append("W" if won else "L")
        if game.get("conferenceGame"):
            conf_wins += int(won)
            conf_losses += int(not won)

    last_game = None
    if played:
        game = played[-1]
        home = game["homeTeamId"] == team_id
        opp_id = game["awayTeamId"] if home else game["homeTeamId"]
        opp = teams_by_id.get(opp_id, {})
        team_pts = game["homePoints"] if home else game["awayPoints"]
        opp_pts = game["awayPoints"] if home else game["homePoints"]
        won = team_pts > opp_pts
        last_game = {
            "date": eastern_date(game["startDate"]),
            "opponent": opp.get("name") or (game["awayTeam"] if home else game["homeTeam"]),
            "site": _site_for(team_id, game),
            "result": f"{'W' if won else 'L'} {team_pts}-{opp_pts}",
        }
    next_game = None
    if upcoming:
        game = upcoming[0]
        home = game["homeTeamId"] == team_id
        opp_id = game["awayTeamId"] if home else game["homeTeamId"]
        opp = teams_by_id.get(opp_id, {})
        next_game = {
            "date": eastern_date(game["startDate"]),
            "opponent": opp.get("name") or (game["awayTeam"] if home else game["homeTeam"]) or "Not available",
            "site": _site_for(team_id, game),
        }
    return {
        "record": f"{wins}-{losses}",
        "conferenceRecord": f"{conf_wins}-{conf_losses}",
        "conferenceWins": conf_wins,
        "conferenceLosses": conf_losses,
        "lastFive": "".join(last_five[-5:]) if last_five else "",
        "lastGame": last_game,
        "nextGame": next_game,
        "gamesPlayed": wins + losses,
    }


def conference_places(teams: list[dict]) -> dict[str, int]:
    places = {}
    by_conf: dict[str, list[dict]] = {}
    for team in teams:
        by_conf.setdefault(team["conferenceId"], []).append(team)
    for members in by_conf.values():
        members = sorted(
            members,
            key=lambda team: (
                -(team["_confWins"] / team["_confPlayed"] if team["_confPlayed"] else 0),
                -team["_confWins"],
                team["rank"],
            ),
        )
        for i, team in enumerate(members, start=1):
            places[team["id"]] = i
    return places


def build_latest(season_data: dict, overrides: dict, config: dict, previous: dict | None = None) -> dict:
    teams = season_data["teams"]
    games = season_data["games"]
    ranking_games = games_for_ranking(games)
    rankings = rank(teams, ranking_games, config)
    teams_by_id = {team["id"]: team for team in teams}

    enriched = []
    d1_played_counts = []
    completed_dates = []
    for team in teams:
        stats = team_results(team["id"], games, teams_by_id)
        item = dict(team)
        item.update(stats)
        item["_confWins"] = stats["conferenceWins"]
        item["_confLosses"] = stats["conferenceLosses"]
        item["_confPlayed"] = stats["conferenceWins"] + stats["conferenceLosses"]
        rank_row = next(row for row in rankings if row["teamId"] == team["id"])
        item["rank"] = rank_row["rank"]
        d1_played_counts.append(rank_row["d1Games"])
        enriched.append(item)
    for game in games:
        if game.get("status") == "final" and game.get("startDate"):
            completed_dates.append(eastern_date(game["startDate"]))

    places = conference_places(enriched)
    projection_input = []
    for team in enriched:
        projection_input.append(
            {
                **team,
                "conferenceRecord": team["conferenceRecord"],
            }
        )
    projection = project(projection_input, rankings, overrides, config)
    projected_by_id = {row["teamId"]: row for row in projection["teams"]}
    ineligible_ids = resolve_ineligible(teams, overrides)

    previous_ranks = {}
    previous_is_weekly = False
    if previous and previous.get("generatedAt"):
        try:
            previous_time = datetime.fromisoformat(previous["generatedAt"].replace("Z", "+00:00"))
            previous_is_weekly = datetime.now(timezone.utc) - previous_time >= timedelta(days=6)
        except ValueError:
            previous_is_weekly = False
    if previous_is_weekly:
        for team in previous.get("teams") or []:
            previous_ranks[team["id"]] = team.get("rank")

    out_teams = []
    for team in sorted(enriched, key=lambda item: item["rank"]):
        proj = projected_by_id[team["id"]]
        rank_change = None
        if team["id"] in previous_ranks and previous_ranks[team["id"]] is not None:
            rank_change = previous_ranks[team["id"]] - team["rank"]
        out_teams.append(
            {
                "id": team["id"],
                "slug": team["slug"],
                "name": team["name"],
                "aliases": team.get("aliases") or [],
                "conferenceId": team["conferenceId"],
                "rank": team["rank"],
                "rankChange": rank_change,
                "status": proj["status"],
                "spotsFromCutoff": proj["spotsFromCutoff"] if proj["spotsFromCutoff"] is not None else 0,
                "record": team["record"],
                "conferenceRecord": team["conferenceRecord"],
                "conferenceRank": places[team["id"]],
                "lastFive": team["lastFive"],
                "lastGame": team["lastGame"],
                "nextGame": team["nextGame"],
                "ineligible": team["id"] in ineligible_ids,
            }
        )

    conferences_out = []
    for conference in season_data["conferences"]:
        members = [team for team in out_teams if team["conferenceId"] == conference["id"]]
        if not members:
            continue
        ranks = sorted(team["rank"] for team in members)
        mid = ranks[len(ranks) // 2]
        conferences_out.append(
            {
                "id": conference["id"],
                "name": conference["name"],
                "shortName": conference["shortName"],
                "abbreviation": conference.get("abbreviation") or conference["shortName"],
                "medianRank": mid,
                "teamsIn": sum(1 for team in members if team["status"] in {"clinched", "leader", "atLarge"}),
            }
        )
    conferences_out.sort(key=lambda item: item["medianRank"])

    d1_played_counts.sort()
    median_games = d1_played_counts[len(d1_played_counts) // 2] if d1_played_counts else 0
    actual_field = overrides.get("actualField") or []
    payload = {
        "schemaVersion": 1,
        "season": season_data["season"],
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "gamesThrough": max(completed_dates) if completed_dates else None,
        "isActualField": bool(actual_field),
        "fieldSize": int(config["fieldSize"]),
        "cutoffRank": projection["cutoffRank"],
        "earlySeason": median_games < int(config.get("earlySeasonMedianGames", 8)),
        "conferences": conferences_out,
        "teams": out_teams,
    }
    if actual_field:
        payload["isActualField"] = True
    return payload
