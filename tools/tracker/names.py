"""Normalize school names for matching public lists to API teams."""

from __future__ import annotations

import re
import unicodedata

# Wikipedia / common names -> extra keys that should match the same school.
ALIASES = {
    "uconn": ["connecticut", "uconn"],
    "connecticut": ["connecticut", "uconn"],
    "nc state": ["nc state", "north carolina state", "n c state"],
    "north carolina state": ["nc state", "north carolina state"],
    "miami fl": ["miami fl", "miami florida", "miami"],
    "miami florida": ["miami fl", "miami florida", "miami"],
    "miami oh": ["miami oh", "miami ohio"],
    "miami ohio": ["miami oh", "miami ohio"],
    "saint marys": ["saint marys", "st marys"],
    "st marys": ["saint marys", "st marys"],
    "saint johns": ["saint johns", "st johns"],
    "st johns": ["saint johns", "st johns"],
    "saint peters": ["saint peters", "st peters"],
    "st peters": ["saint peters", "st peters"],
    "ole miss": ["ole miss", "mississippi"],
    "mississippi": ["ole miss", "mississippi"],
    "vcu": ["vcu", "virginia commonwealth"],
    "virginia commonwealth": ["vcu", "virginia commonwealth"],
    "lsu": ["lsu", "louisiana state"],
    "smu": ["smu", "southern methodist"],
    "tcu": ["tcu", "texas christian"],
    "ucf": ["ucf", "central florida"],
    "uab": ["uab", "alabama birmingham", "alabama-birmingham"],
    "unlv": ["unlv", "nevada las vegas"],
    "usc": ["usc", "southern california"],
    "byu": ["byu", "brigham young"],
    "liu": ["liu", "long island", "long island university"],
    "long island university": ["liu", "long island", "long island university"],
    "umbc": ["umbc", "maryland baltimore county"],
    "hawaii": ["hawaii", "hawai i"],
    "hawai i": ["hawaii", "hawai i"],
    "texas am corpus christi": ["texas am corpus christi", "tamucc", "a&m corpus christi"],
    "fdu": ["fdu", "fairleigh dickinson"],
    "fairleigh dickinson": ["fdu", "fairleigh dickinson"],
    "pitt": ["pitt", "pittsburgh"],
    "pittsburgh": ["pitt", "pittsburgh"],
    "penn": ["penn", "pennsylvania"],
    "pennsylvania": ["penn", "pennsylvania"],
    "grambling": ["grambling", "grambling state"],
    "grambling state": ["grambling", "grambling state"],
    "saint francis": ["saint francis", "st francis", "saint francis pa", "st francis pa"],
    "st francis": ["saint francis", "st francis", "saint francis pa", "st francis pa"],
    "saint francis pa": ["saint francis", "st francis", "saint francis pa", "st francis pa"],
    "st francis pa": ["saint francis", "st francis", "saint francis pa", "st francis pa"],
}


def strip_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_name(value: str) -> str:
    text = strip_accents(value or "").lower()
    text = text.replace("&", " and ")
    text = text.replace("'", "")
    text = re.sub(r"\((fl|florida)\)", " fl", text)
    text = re.sub(r"\((oh|ohio)\)", " oh", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def name_keys(value: str) -> set[str]:
    key = normalize_name(value)
    keys = {key}
    keys.update(ALIASES.get(key, []))
    # Also try without trailing fl/oh markers.
    if key.endswith(" fl"):
        keys.update(name_keys(key[:-3]))
        keys.add(key[:-3] + " florida")
    if key.endswith(" oh"):
        keys.add(key[:-3] + " ohio")
    return {normalize_name(item) for item in keys if item}


def names_match(left: str, right: str) -> bool:
    return bool(name_keys(left) & name_keys(right))


def index_teams_by_name(teams: list[dict]) -> dict[str, dict]:
    index: dict[str, dict] = {}
    for team in teams:
        labels = [team.get("name", ""), team.get("school", ""), team.get("displayName", "")]
        labels.extend(team.get("aliases") or [])
        for label in labels:
            for key in name_keys(label):
                index.setdefault(key, team)
    return index


def find_team(teams_by_name: dict[str, dict], name: str) -> dict | None:
    for key in name_keys(name):
        if key in teams_by_name:
            return teams_by_name[key]
    return None
