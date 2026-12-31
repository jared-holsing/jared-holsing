"""Project the NCAA tournament field from ranks and overrides."""

from __future__ import annotations

from collections import defaultdict

from .names import find_team, index_teams_by_name


def _eligible(team: dict, ineligible_ids: set[str]) -> bool:
    return team["id"] not in ineligible_ids and not team.get("ineligible")


def resolve_ineligible(teams: list[dict], overrides: dict) -> set[str]:
    index = index_teams_by_name(teams)
    ids = set()
    for entry in overrides.get("ineligible") or []:
        name = entry["name"] if isinstance(entry, dict) else str(entry)
        team = find_team(index, name)
        if team:
            ids.add(team["id"])
    return ids


def conference_record_pct(team: dict) -> float:
    record = team.get("conferenceRecord") or "0-0"
    try:
        wins, losses = record.split("-")
        wins_i, losses_i = int(wins), int(losses)
    except ValueError:
        return 0.0
    played = wins_i + losses_i
    return wins_i / played if played else 0.0


def choose_leader(members: list[dict], rank_by_id: dict[str, int], rule: str) -> dict | None:
    eligible = [team for team in members if not team.get("_ineligible")]
    if not eligible:
        return None
    if rule == "standings":
        eligible.sort(
            key=lambda team: (
                -conference_record_pct(team),
                rank_by_id.get(team["id"], 10**9),
                team["name"],
            )
        )
    else:
        eligible.sort(key=lambda team: (rank_by_id.get(team["id"], 10**9), team["name"]))
    return eligible[0]


def project(teams: list[dict], rankings: list[dict], overrides: dict, config: dict) -> dict:
    rank_by_id = {row["teamId"]: row["rank"] for row in rankings}
    score_by_id = {row["teamId"]: row["score"] for row in rankings}
    ineligible_ids = resolve_ineligible(teams, overrides)
    clinched_map = overrides.get("clinched") or {}
    name_index = index_teams_by_name(teams)

    prepared = []
    for team in teams:
        item = dict(team)
        item["_ineligible"] = team["id"] in ineligible_ids
        item["rank"] = rank_by_id.get(team["id"])
        item["score"] = score_by_id.get(team["id"])
        prepared.append(item)

    by_conf: dict[str, list[dict]] = defaultdict(list)
    for team in prepared:
        by_conf[team["conferenceId"]].append(team)

    automatic_ids = set()
    status = {team["id"]: "out" for team in prepared}
    leader_rule = config.get("leaderRule", "rank")

    for conference_id, members in by_conf.items():
        clinched_team = None
        clinched_name = clinched_map.get(conference_id) or clinched_map.get(
            members[0].get("conferenceName", "")
        )
        if clinched_name:
            found = find_team(name_index, clinched_name)
            if found and found["conferenceId"] == conference_id and found["id"] not in ineligible_ids:
                clinched_team = next(team for team in members if team["id"] == found["id"])
        if clinched_team:
            status[clinched_team["id"]] = "clinched"
            automatic_ids.add(clinched_team["id"])
            continue
        leader = choose_leader(members, rank_by_id, leader_rule)
        if leader:
            status[leader["id"]] = "leader"
            automatic_ids.add(leader["id"])

    field_size = int(config["fieldSize"])
    at_large_spots = field_size - len(automatic_ids)
    remaining = [
        team
        for team in prepared
        if team["id"] not in automatic_ids and not team["_ineligible"]
    ]
    remaining.sort(key=lambda team: (team["rank"] or 10**9, team["name"]))
    at_large = remaining[: max(at_large_spots, 0)]
    for team in at_large:
        status[team["id"]] = "atLarge"

    cutoff_rank = at_large[-1]["rank"] if at_large else 0
    at_large_pool = remaining  # eligible teams competing for at-large spots
    pool_order = {team["id"]: i for i, team in enumerate(at_large_pool, start=1)}
    cutoff_pool_slot = len(at_large)

    projected = []
    for team in prepared:
        pool_slot = pool_order.get(team["id"])
        if pool_slot is None:
            spots = None
        else:
            # Last at-large team is 0. Better at-large teams are positive.
            # The first team out is -1.
            spots = cutoff_pool_slot - pool_slot
        projected.append(
            {
                "teamId": team["id"],
                "name": team["name"],
                "conferenceId": team["conferenceId"],
                "rank": team["rank"],
                "status": "out" if team["_ineligible"] else status[team["id"]],
                "ineligible": team["_ineligible"],
                "spotsFromCutoff": spots,
            }
        )

    field = [row for row in projected if row["status"] in {"clinched", "leader", "atLarge"}]
    return {
        "teams": projected,
        "automaticBids": len(automatic_ids),
        "atLargeSpots": at_large_spots,
        "cutoffRank": cutoff_rank,
        "fieldSize": len(field),
        "field": field,
    }
