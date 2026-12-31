"""Write a made-up latest.json for local page work. Never deploy this file."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "tournament-tracker" / "data" / "latest.json"

CONFERENCES = [
    "Amber", "Birch", "Cedar", "Drift", "Elm", "Flint", "Grove", "Harbor",
    "Ivory", "Juniper", "Keel", "Lumen", "Maple", "North", "Oak", "Prairie",
    "Quartz", "Ridge", "Summit", "Timber", "Umber", "Vale", "Willow", "Yale",
    "Zinc", "Alder", "Brook", "Cliff", "Dune", "Field", "Glen", "Heath",
]
SCHOOLS = [
    "Lakeside", "Pine State", "Harbor College", "Redfield", "Copper Tech",
    "Westbridge", "New Orchard", "Hilltop", "Founders", "North Hall",
    "Eastmere", "Southwick", "Westmere", "Clearwater", "Stonebridge",
]


def main() -> None:
    conferences = []
    teams = []
    team_id = 1
    field_size = 76
    for index, short in enumerate(CONFERENCES, start=1):
        conferences.append(
            {
                "id": str(index),
                "name": f"{short} Conference",
                "shortName": short,
                "abbreviation": short[:4].upper(),
                "medianRank": 0,
                "teamsIn": 0,
            }
        )
        for seat in range(11):
            name = f"{SCHOOLS[(index + seat) % len(SCHOOLS)]} {short} {seat + 1}"
            rank = (index - 1) * 11 + seat + 1
            teams.append(
                {
                    "id": str(team_id),
                    "slug": name.lower().replace(" ", "-"),
                    "name": name,
                    "aliases": [short, f"{short} {seat + 1}"],
                    "conferenceId": str(index),
                    "rank": rank,
                    "rankChange": (seat % 5) - 2,
                    "status": "out",
                    "spotsFromCutoff": 0,
                    "record": f"{18 - seat}-{seat + 2}",
                    "conferenceRecord": f"{10 - seat}-{seat}",
                    "conferenceRank": seat + 1,
                    "lastFive": "WWLWW" if seat < 4 else "LWLLW",
                    "lastGame": {
                        "date": "2026-12-29",
                        "opponent": f"{SCHOOLS[seat % len(SCHOOLS)]} Rival",
                        "site": "home" if seat % 2 == 0 else "away",
                        "result": "W 74-68" if seat < 6 else "L 61-70",
                    },
                    "nextGame": {
                        "date": "2027-01-02",
                        "opponent": f"{SCHOOLS[(seat + 3) % len(SCHOOLS)]} Next",
                        "site": "away" if seat % 2 == 0 else "home",
                    },
                    "ineligible": False,
                }
            )
            team_id += 1

    # Two Miami-style schools so a search for Miami can offer both.
    teams[0]["name"] = "Miami Lakeside"
    teams[0]["slug"] = "miami-lakeside"
    teams[0]["aliases"] = ["Miami", "Miami FL"]
    teams[11]["name"] = "Miami Hilltop"
    teams[11]["slug"] = "miami-hilltop"
    teams[11]["aliases"] = ["Miami", "Miami OH"]
    teams[20]["name"] = "Connecticut Harbor"
    teams[20]["aliases"] = ["UConn"]
    teams[21]["ineligible"] = True
    teams[21]["status"] = "out"

    leaders = {}
    for team in teams:
        if team["conferenceId"] not in leaders and not team["ineligible"]:
            leaders[team["conferenceId"]] = team
            team["status"] = "leader"
    remaining = [team for team in teams if team["status"] != "leader" and not team["ineligible"]]
    remaining.sort(key=lambda team: team["rank"])
    at_large_spots = field_size - len(leaders)
    for team in remaining[:at_large_spots]:
        team["status"] = "atLarge"
    cutoff = remaining[at_large_spots - 1]["rank"]
    pool = remaining
    for i, team in enumerate(pool, start=1):
        team["spotsFromCutoff"] = at_large_spots - i
    for team in teams:
        if team["status"] == "leader" or team["ineligible"]:
            team["spotsFromCutoff"] = 0

    for conference in conferences:
        members = [team for team in teams if team["conferenceId"] == conference["id"]]
        ranks = sorted(team["rank"] for team in members)
        conference["medianRank"] = ranks[len(ranks) // 2]
        conference["teamsIn"] = sum(1 for team in members if team["status"] in {"leader", "atLarge", "clinched"})
    conferences.sort(key=lambda item: item["medianRank"])

    payload = {
        "schemaVersion": 1,
        "season": 2027,
        "generatedAt": "2026-12-31T17:00:00Z",
        "gamesThrough": "2026-12-30",
        "isActualField": False,
        "fieldSize": field_size,
        "cutoffRank": cutoff,
        "earlySeason": False,
        "conferences": conferences,
        "teams": teams,
        "fixture": True,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"Wrote fixture {OUT}")


if __name__ == "__main__":
    main()
