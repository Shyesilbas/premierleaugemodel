"""Referees of a league season from the Transfermarkt matchday pages, for seasons the league's own feed and ESPN leave blank.

Serie A is the case: the Lega Serie A API names no officials and ESPN lists the referee only for part of the matches
(none before 2022/23), while every Transfermarkt matchday page
(``/<league>/spieltag/wettbewerb/<code>/saison_id/<year>/spieltag/<n>``) prints "Referee: <name>" under each match once
the referee is appointed. A page is kept under ``data/competitions/<key>/raw/transfermarkt/matchdays/<season>/<nn>.html``
and read again only while one of its matches has no referee yet, so a closed season never asks again.

Each match box is paired with a local fixture of the same matchday by club names (``club_similarity`` of both clubs,
best pairs first), so no Transfermarkt club ids need to be mapped.
"""

from __future__ import annotations

import html as html_lib
import logging
import re
from typing import Any, Dict, List, Optional

from src.ingest.club_names import club_similarity
from src.ingest.fetch_transfermarkt_league import BASE, Client, write_text
from src.ingest.raw_store import provider_dir

logger = logging.getLogger("transfermarkt_referees")

PROVIDER = "transfermarkt"
MIN_PAIR_SIMILARITY = 0.6  # per club; both clubs of a pair must reach it
_CLUB = re.compile(r'class="[^"]*hide-for-small spieltagsansicht-vereinsname"[^>]*>.*?<a title="([^"]+)"[^>]*>([^<]+)</a>', re.S)
_REFEREE = re.compile(r'Referee:\s*<a title="([^"]+)"')


def matchday_url(code: str, start_year: int, matchday: int) -> str:
    return f"{BASE}/x/spieltag/wettbewerb/{code}/saison_id/{start_year}/spieltag/{matchday}"


def _page_path(competition_key: str, season: str, matchday: int):
    return provider_dir(competition_key, PROVIDER) / "matchdays" / season / f"{matchday:02d}.html"


def parse_matchday(page: str) -> List[Dict[str, Any]]:
    """[{"home": short name, "home_full": ..., "away": ..., "away_full": ..., "referee": name or None}] per match box."""
    out = []
    for box in page.split('<div class="box"')[1:]:
        clubs = _CLUB.findall(box)
        if len(clubs) < 2:
            continue
        referee = _REFEREE.search(box)
        (home_full, home), (away_full, away) = clubs[0], clubs[1]
        out.append({"home": html_lib.unescape(home.strip()), "home_full": html_lib.unescape(home_full),
                    "away": html_lib.unescape(away.strip()), "away_full": html_lib.unescape(away_full),
                    "referee": html_lib.unescape(referee.group(1)).strip() if referee else None})
    return out


def _similarity(a_short: str, a_full: str, b: str) -> float:
    return max(club_similarity(a_short, b), club_similarity(a_full, b))


def pair_referees(boxes: List[Dict[str, Any]], fixtures: List[Dict[str, Any]]) -> Dict[int, str]:
    """fixtures: [{"match_id", "home_name", "away_name"}] of one matchday -> {match_id: referee}."""
    scored = []
    for i, box in enumerate(boxes):
        if not box.get("referee"):
            continue
        for fixture in fixtures:
            home = _similarity(box["home"], box["home_full"], fixture["home_name"])
            away = _similarity(box["away"], box["away_full"], fixture["away_name"])
            if min(home, away) >= MIN_PAIR_SIMILARITY:
                scored.append((home + away, i, fixture["match_id"]))
    used_boxes, out = set(), {}
    for _, i, match_id in sorted(scored, key=lambda row: -row[0]):
        if i in used_boxes or match_id in out:
            continue
        used_boxes.add(i)
        out[match_id] = boxes[i]["referee"]
    return out


def season_referees(competition_key: str, code: str, season: str, fixtures_by_matchday: Dict[int, List[Dict[str, Any]]],
                    client: Optional[Client] = None) -> Dict[int, str]:
    """{local match id: referee} for the given matchdays; pages on disk are reused, the rest fetched one at a time."""
    start_year = int(season.split("_")[0])
    out: Dict[int, str] = {}
    for matchday, fixtures in sorted(fixtures_by_matchday.items()):
        path = _page_path(competition_key, season, matchday)
        page = path.read_text(encoding="utf-8") if path.exists() else None
        if page is None or not all(box.get("referee") for box in parse_matchday(page)):
            client = client or Client()
            fresh = client.get(matchday_url(code, start_year, matchday))
            if fresh:
                write_text(path, fresh)
                page = fresh
        if not page:
            logger.warning("Transfermarkt matchday %s/%s unavailable", season, matchday)
            continue
        paired = pair_referees(parse_matchday(page), fixtures)
        if len(paired) < len(fixtures):
            logger.info("Transfermarkt matchday %s/%s: %d of %d matches paired", season, matchday, len(paired), len(fixtures))
        out.update(paired)
    return out
