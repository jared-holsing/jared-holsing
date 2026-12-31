"""Fetch one season from CollegeBasketballData.com.

Raw responses are cached only in the gitignored cache folder. Callers receive
normalized teams and games, never a published raw feed.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .names import normalize_name

ROOT = Path(__file__).resolve().parent
CACHE_DIR = ROOT / "cache"
CONFIG_PATH = ROOT / "config.json"
USER_AGENT = "jaredholsing-tournament-tracker/1.0 (+https://jaredholsing.com/tournament-tracker/)"


class FetchError(RuntimeError):
    pass


def load_config() -> dict:
    return json.loads(CONFIG_PATH.read_text())


def api_key() -> str:
    key = os.environ.get("CBBD_API_KEY", "").strip()
    if not key:
        raise FetchError(
            "CBBD_API_KEY is not set. Add it as an environment secret; do not paste it into chat."
        )
    return key


def _cache_path(season: int, label: str) -> Path:
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in label)
    return CACHE_DIR / str(season) / f"{safe}.json"


def _read_cache(path: Path):
    if path.exists():
        return json.loads(path.read_text())
    return None


def _write_cache(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload))


def api_get(path: str, params: dict | None = None, season: int | None = None, cache_label: str | None = None):
    config = load_config()
    cache_file = None
    if season is not None and cache_label:
        cache_file = _cache_path(season, cache_label)
        cached = _read_cache(cache_file)
        if cached is not None:
            return cached

    query = urllib.parse.urlencode({k: v for k, v in (params or {}).items() if v is not None})
    url = config["apiBase"].rstrip("/") + path
    if query:
        url = f"{url}?{query}"
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {api_key()}",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    last_error = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = json.loads(response.read().decode())
            if cache_file is not None:
                _write_cache(cache_file, payload)
            return payload
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code in {429, 500, 502, 503, 504} and attempt < 3:
                time.sleep(2 ** attempt)
                continue
            body = exc.read().decode(errors="replace")[:200]
            raise FetchError(f"API {path} failed with HTTP {exc.code}: {body}") from exc
        except urllib.error.URLError as exc:
            last_error = exc
            if attempt < 3:
                time.sleep(2 ** attempt)
                continue
            raise FetchError(f"API {path} failed: {exc}") from exc
    raise FetchError(f"API {path} failed: {last_error}")


def season_window(season: int) -> tuple[datetime, datetime]:
    # CBBD season is the championship year: 2027 means 2026-27.
    start = datetime(season - 1, 10, 15, tzinfo=timezone.utc)
    end = datetime(season, 5, 1, tzinfo=timezone.utc)
    return start, end


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_games(season: int) -> list[dict]:
    config = load_config()
    limit = int(config.get("gamesPageLimit", 3000))
    start, end = season_window(season)
    pending = [(start, end)]
    games_by_id: dict[int, dict] = {}
    slice_index = 0
    while pending:
        slice_start, slice_end = pending.pop()
        slice_index += 1
        label = f"games_{_iso(slice_start)}_{_iso(slice_end)}"
        rows = api_get(
            "/games",
            {
                "season": season,
                "startDateRange": _iso(slice_start),
                "endDateRange": _iso(slice_end),
            },
            season=season,
            cache_label=label,
        )
        if not isinstance(rows, list):
            raise FetchError("Games endpoint did not return a list.")
        if len(rows) >= limit:
            if slice_end - slice_start <= timedelta(hours=12):
                raise FetchError(
                    f"A games slice still returned {len(rows)} rows after splitting: {label}"
                )
            midpoint = slice_start + (slice_end - slice_start) / 2
            pending.append((slice_start, midpoint))
            pending.append((midpoint, slice_end))
            continue
        for row in rows:
            games_by_id[int(row["id"])] = row
    return list(games_by_id.values())


def _aliases_for(team: dict) -> list[str]:
    aliases = []
    for key in ("abbreviation", "shortDisplayName"):
        value = team.get(key)
        if value and value not in aliases and value != team.get("school"):
            aliases.append(value)
    school = team.get("school") or ""
    extra = {
        "Connecticut": ["UConn"],
        "UConn": ["Connecticut"],
        "North Carolina State": ["NC State", "N.C. State"],
        "Miami": ["Miami FL", "Miami Florida", "Miami (FL)"],
        "Miami FL": ["Miami FL", "Miami Florida", "Miami (FL)"],
        "Miami OH": ["Miami OH", "Miami Ohio", "Miami (OH)"],
        "Miami (OH)": ["Miami OH", "Miami Ohio", "Miami (OH)"],
        "Mississippi": ["Ole Miss"],
        "Virginia Commonwealth": ["VCU"],
        "Saint Mary's": ["St Mary's", "Saint Marys", "St Marys"],
        "St. John's": ["St Johns", "Saint John's", "Saint Johns"],
        "Saint John's": ["St Johns", "St. John's", "Saint Johns"],
        "Grambling": ["Grambling State"],
        "St. Francis (PA)": ["Saint Francis", "St Francis"],
    }
    aliases.extend(extra.get(school, []))
    return aliases


def normalize_team(raw: dict, conferences_by_id: dict[int, dict]) -> dict:
    conference_id = raw.get("conferenceId")
    conference = conferences_by_id.get(conference_id) if conference_id is not None else None
    school = raw.get("school") or raw.get("displayName") or ""
    slug = normalize_name(school).replace(" ", "-")
    return {
        "id": str(raw["id"]),
        "sourceId": raw.get("sourceId"),
        "name": school,
        "school": school,
        "displayName": raw.get("displayName") or school,
        "abbreviation": raw.get("abbreviation"),
        "aliases": _aliases_for(raw),
        "slug": slug,
        "conferenceId": str(conference_id) if conference_id is not None else "",
        "conferenceName": (conference or {}).get("name") or raw.get("conference") or "",
        "conferenceShortName": (conference or {}).get("shortName")
        or (conference or {}).get("abbreviation")
        or raw.get("conference")
        or "",
    }


def normalize_game(raw: dict) -> dict:
    return {
        "id": str(raw["id"]),
        "season": raw.get("season"),
        "seasonType": raw.get("seasonType"),
        "startDate": raw.get("startDate"),
        "neutralSite": bool(raw.get("neutralSite")),
        "conferenceGame": bool(raw.get("conferenceGame")),
        "tournament": raw.get("tournament"),
        "status": raw.get("status"),
        "homeTeamId": str(raw["homeTeamId"]),
        "awayTeamId": str(raw["awayTeamId"]),
        "homeTeam": raw.get("homeTeam"),
        "awayTeam": raw.get("awayTeam"),
        "homeConferenceId": raw.get("homeConferenceId"),
        "awayConferenceId": raw.get("awayConferenceId"),
        "homePoints": raw.get("homePoints"),
        "awayPoints": raw.get("awayPoints"),
        "homeWinner": raw.get("homeWinner"),
        "awayWinner": raw.get("awayWinner"),
    }


def getSeason(season: int) -> dict:
    """Return {teams, games, conferences} for one season."""
    raw_teams = api_get("/teams", {"season": season}, season=season, cache_label="teams")
    raw_conferences = api_get("/conferences", season=season, cache_label="conferences")
    if not isinstance(raw_teams, list) or not isinstance(raw_conferences, list):
        raise FetchError("Teams or conferences endpoint did not return a list.")
    conferences = []
    conferences_by_id = {}
    for row in raw_conferences:
        item = {
            "id": str(row["id"]),
            "name": row.get("name") or "",
            "shortName": row.get("shortName") or row.get("abbreviation") or row.get("name") or "",
            "abbreviation": row.get("abbreviation") or "",
        }
        conferences.append(item)
        conferences_by_id[int(row["id"])] = item
    teams = [normalize_team(row, conferences_by_id) for row in raw_teams]
    games = [normalize_game(row) for row in fetch_games(season)]
    return {"season": season, "teams": teams, "games": games, "conferences": conferences}


def _inspect_windows(season: int) -> list[tuple[datetime, datetime]]:
    start, end = season_window(season)
    windows = [
        (start, start + timedelta(days=21)),
        (datetime(season - 1, 11, 10, tzinfo=timezone.utc), datetime(season - 1, 11, 24, tzinfo=timezone.utc)),
        (datetime(season - 1, 12, 1, tzinfo=timezone.utc), datetime(season - 1, 12, 15, tzinfo=timezone.utc)),
        (datetime(season, 1, 8, tzinfo=timezone.utc), datetime(season, 1, 22, tzinfo=timezone.utc)),
        (datetime(season, 2, 1, tzinfo=timezone.utc), datetime(season, 2, 15, tzinfo=timezone.utc)),
    ]
    clipped = []
    now = datetime.now(timezone.utc)
    for window_start, window_end in windows:
        if window_start >= end or window_start > now:
            continue
        clipped.append((max(window_start, start), min(window_end, end, now + timedelta(days=1))))
    return clipped


def inspect_sample(season: int) -> dict:
    """Fetch one real response and return field names only, for confirmation."""
    teams = api_get("/teams", {"season": season}, season=season, cache_label="teams")
    conferences = api_get("/conferences", season=season, cache_label="conferences")
    games: list[dict] = []
    sample_window = None
    for index, (window_start, window_end) in enumerate(_inspect_windows(season)):
        rows = api_get(
            "/games",
            {
                "season": season,
                "startDateRange": _iso(window_start),
                "endDateRange": _iso(window_end),
            },
            season=season,
            cache_label=f"inspect_{season}_{index}",
        )
        if isinstance(rows, list) and rows:
            games = rows
            sample_window = {"start": _iso(window_start), "end": _iso(window_end)}
            break
    team = teams[0] if teams else {}
    game = games[0] if games else {}
    conference = conferences[0] if conferences else {}
    non_d1 = [
        row
        for row in games
        if row.get("homeConferenceId") is None or row.get("awayConferenceId") is None
    ]
    neutral_games = [row for row in games if row.get("neutralSite") is True]
    conference_games = [row for row in games if row.get("conferenceGame") is True]
    return {
        "season": season,
        "teamCount": len(teams),
        "conferenceCount": len(conferences),
        "sampleGameCount": len(games),
        "sampleWindow": sample_window,
        "teamFields": sorted(team.keys()),
        "gameFields": sorted(game.keys()),
        "conferenceFields": sorted(conference.keys()),
        "sampleSeasonValue": game.get("season"),
        "sampleSeasonLabel": game.get("seasonLabel"),
        "neutralSitePresent": "neutralSite" in game,
        "conferenceGamePresent": "conferenceGame" in game,
        "neutralSiteTrueInSample": len(neutral_games),
        "conferenceGameTrueInSample": len(conference_games),
        "nullConferenceGamesInSample": len(non_d1),
        "sampleHasHomePoints": "homePoints" in game,
        "sampleStatusValues": sorted({str(row.get("status")) for row in games}),
        "sampleSeasonTypeValues": sorted({str(row.get("seasonType")) for row in games}),
    }
