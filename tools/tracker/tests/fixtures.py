"""Made-up schools for unit tests. These names are never deployed."""

from __future__ import annotations


def team(team_id: str, name: str, conference_id: str, conference_name: str, conference_record: str = "0-0") -> dict:
    return {
        "id": team_id,
        "name": name,
        "school": name,
        "slug": name.lower().replace(" ", "-"),
        "aliases": [],
        "conferenceId": conference_id,
        "conferenceName": conference_name,
        "conferenceShortName": conference_name,
        "conferenceRecord": conference_record,
    }


def ranking(team_id: str, rank: int, score: float | None = None) -> dict:
    return {"teamId": team_id, "rank": rank, "score": score if score is not None else 100 - rank, "name": team_id}


def sample_league():
    teams = [
        team("1", "Harbor College", "A", "North", "8-2"),
        team("2", "Pine State", "A", "North", "7-3"),
        team("3", "Lakeside", "A", "North", "4-6"),
        team("4", "Redfield", "B", "South", "9-1"),
        team("5", "Copper Tech", "B", "South", "6-4"),
        team("6", "Westbridge", "B", "South", "2-8"),
        team("7", "New Orchard", "C", "West", "5-5"),
        team("8", "Hilltop", "C", "West", "5-5"),
        team("9", "Founders", "C", "West", "1-9"),
    ]
    rankings = [ranking(str(i), i) for i in range(1, 10)]
    conferences = [
        {"id": "A", "name": "North", "shortName": "North"},
        {"id": "B", "name": "South", "shortName": "South"},
        {"id": "C", "name": "West", "shortName": "West"},
    ]
    return teams, rankings, conferences


def fake_latest(team_count: int = 360, conference_count: int = 32, field_size: int = 76) -> dict:
    conferences = []
    teams = []
    remaining_at_large = field_size - conference_count
    for c in range(conference_count):
        conferences.append({"id": str(c + 1), "name": f"Conf {c+1}", "shortName": f"C{c+1}", "medianRank": c + 1, "teamsIn": 1})
    for i in range(team_count):
        conf = str((i % conference_count) + 1)
        rank = i + 1
        if i < conference_count:
            status = "leader"
        elif i < conference_count + remaining_at_large:
            status = "atLarge"
        else:
            status = "out"
        teams.append(
            {
                "id": str(i + 1),
                "slug": f"school-{i+1}",
                "name": f"School {i+1}",
                "aliases": [],
                "conferenceId": conf,
                "rank": rank,
                "rankChange": None,
                "status": status,
                "spotsFromCutoff": 0,
                "record": "0-0",
                "conferenceRecord": "0-0",
                "conferenceRank": 1,
                "lastFive": "",
                "lastGame": None,
                "nextGame": None,
            }
        )
    # Give each conference exactly one leader: first team of each conference.
    leaders = {}
    for team in teams:
        if team["conferenceId"] not in leaders:
            leaders[team["conferenceId"]] = team["id"]
            team["status"] = "leader"
        elif team["status"] == "leader":
            team["status"] = "out"
    at_large_needed = field_size - conference_count
    assigned = 0
    for team in teams:
        if team["status"] == "leader":
            continue
        if assigned < at_large_needed:
            team["status"] = "atLarge"
            assigned += 1
        else:
            team["status"] = "out"
    return {
        "schemaVersion": 1,
        "season": 2027,
        "generatedAt": "2026-12-31T00:00:00Z",
        "gamesThrough": "2026-12-30",
        "isActualField": False,
        "fieldSize": field_size,
        "cutoffRank": conference_count + at_large_needed,
        "conferences": conferences,
        "teams": teams,
    }
