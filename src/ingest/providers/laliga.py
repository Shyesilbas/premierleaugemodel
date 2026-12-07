"""La Liga fixtures from LaLiga's own public pages (laliga.com), plus the ESPN match summary (``espn_soccer``).

laliga.com is a Next.js site: every page carries its data as JSON in ``<script id="__NEXT_DATA__">``. Two pages are read,
no key and no private API:

* the gameweek results page ``/en-GB/laliga-easports/results/<2019-20>/gameweek-<n>`` (every season from 2019/20, 38
  per season): per match LaLiga's id and slug, scheduled kick-off, status, score, both clubs (id, names, crest), the
  stadium and the officials (``persons_role``; role 5 is the referee). This is the fixture master for every season.
* the match page ``/en-GB/match/<slug>`` (only from 2023/24; older slugs answer 404): Opta team statistics with the
  Premier League's stat names (``won_corners``, ``total_throws``, ``total_offside``, ``fk_foul_lost``...), formations,
  lineups with photos, the head coach and the bookings and substitutions.

A gameweek page whose matches have all finished is kept on disk for good, so closed seasons are read once. An open
gameweek is read again while its next kick-off is at most ``GAMEWEEK_LOOKAHEAD`` away (times, referees) or its copy is
older than ``GAMEWEEK_MAX_AGE`` (rescheduled matches further ahead).

LaLiga ids are small integers; the local store shares one integer key per match and per team across competitions, so
they are shifted into ranges no other feed uses: ``match_id = 6_000_000_000 + id``, ``team_id = 60_000_000 + id``.
"""

from __future__ import annotations

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from src.ingest.base_provider import BaseIngestionProvider
from src.ingest.espn_soccer import ESPN_PROVIDER, session
from src.ingest.public_feeds import get_text
from src.ingest.raw_store import match_payload_path, provider_dir, write_json

logger = logging.getLogger("laliga_provider")

COMPETITION_KEY = "la_liga"
LALIGA_PROVIDER = "LALIGA"
ESPN_LEAGUE = "esp.1"
SITE = "https://www.laliga.com/en-GB"
MATCH_ID_OFFSET = 6_000_000_000
TEAM_ID_OFFSET = 60_000_000
FIRST_SEASON_YEAR = 2019  # older results pages exist but the app starts with 2019/20 like the other leagues
FIRST_MATCH_PAGE_YEAR = 2023  # match pages (Opta statistics, lineups) answer 404 before 2023/24
MADRID = ZoneInfo("Europe/Madrid")
GAMEWEEKS = 38
REFEREE_ROLE = 5
GAMEWEEK_LOOKAHEAD = timedelta(days=10)
GAMEWEEK_MAX_AGE = timedelta(hours=24)
DISPLAY_TZ = ZoneInfo("Europe/London")  # same clock as the Premier League, UEFA and Bundesliga labels
FINISHED = "FullTime"


def local_match_id(laliga_id: int) -> int:
    return MATCH_ID_OFFSET + int(laliga_id)


def local_team_id(laliga_id: int) -> int:
    return TEAM_ID_OFFSET + int(laliga_id)


def season_start_year(season: str) -> int:
    return int(season.split("_")[0])


def season_path_label(season: str) -> str:
    """'2019_20' -> '2019-20' (the URL form)."""
    return season.replace("_", "-")


def gameweek_url(season: str, week: int) -> str:
    return f"{SITE}/laliga-easports/results/{season_path_label(season)}/gameweek-{week}"


def match_url(slug: str) -> str:
    return f"{SITE}/match/{slug}"


def has_match_pages(season: str) -> bool:
    return season_start_year(season) >= FIRST_MATCH_PAGE_YEAR


def next_data(html: Optional[str]) -> Optional[Dict[str, Any]]:
    """The page's ``props.pageProps`` from its ``__NEXT_DATA__`` script, or None."""
    if not html:
        return None
    found = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not found:
        return None
    return ((json.loads(found.group(1)) or {}).get("props") or {}).get("pageProps")


def kickoff_utc(match: Dict[str, Any]) -> Optional[datetime]:
    raw = match.get("time") or match.get("date")
    if not raw:
        return None
    return datetime.fromisoformat(raw).astimezone(timezone.utc)


def has_kickoff_time(match: Dict[str, Any]) -> bool:
    """LaLiga leaves ``time`` empty (only a ``date`` at 00:00 UTC) until a kick-off is fixed, and on some old gameweeks."""
    ko = kickoff_utc(match)
    return bool(match.get("time")) and ko is not None and ko.astimezone(MADRID).strftime("%H:%M") != "00:00"


def is_finished(match: Dict[str, Any]) -> bool:
    return match.get("status") == FINISHED and match.get("home_score") is not None and match.get("away_score") is not None


def _team(team: Dict[str, Any]) -> Dict[str, Any]:
    return {k: team.get(k) for k in ("id", "slug", "name", "nickname", "shortname")} | {"crest": (team.get("shield") or {}).get("url")}


def trim_gameweek(props: Dict[str, Any], season: str) -> Dict[str, Any]:
    """The fields the app reads from a gameweek page."""
    gameweek = props.get("gameweek") or {}
    matches = []
    for m in props.get("matches") or []:
        matches.append({
            "id": m.get("id"), "slug": m.get("slug"), "date": m.get("date"), "time": m.get("time"), "status": m.get("status"),
            "home_score": m.get("home_score"), "away_score": m.get("away_score"),
            "home_team": _team(m.get("home_team") or {}), "away_team": _team(m.get("away_team") or {}),
            "venue": (m.get("venue") or {}).get("name"),
            "persons_role": [{"name": (r.get("person") or {}).get("name"), "role": (r.get("role") or {}).get("id")}
                             for r in m.get("persons_role") or []],
            "week": gameweek.get("week"), "_season": season,
        })
    return {"week": gameweek.get("week"), "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "matches": matches}


def trim_match_page(props: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Opta team statistics, formations, lineups and events of one match page; None when the page has no statistics."""
    data = props.get("data") or {}
    stats = data.get("stats") or {}
    if not (stats.get("home") or stats.get("away")):
        return None
    match = props.get("match") or {}
    return {
        "id": match.get("id"), "opta_id": match.get("opta_id"),
        "home_formation": match.get("home_formation"), "away_formation": match.get("away_formation"),
        "home_team_id": (match.get("home_team") or {}).get("id"), "away_team_id": (match.get("away_team") or {}).get("id"),
        "stats": stats, "lineups": data.get("lineups") or {},
        "events": [{
            "kind": (e.get("match_event_kind") or {}).get("name"), "collection": (e.get("match_event_kind") or {}).get("collection"),
            "team_id": ((e.get("lineup") or {}).get("team") or {}).get("id"), "person": ((e.get("lineup") or {}).get("person") or {}).get("name"),
            "minute": e.get("minute"), "period": e.get("period"),
        } for e in props.get("events") or []],
    }


# ---------------------------------------------------------------- gameweek cache


def _gameweek_path(season: str, week: int):
    return provider_dir(COMPETITION_KEY, LALIGA_PROVIDER) / "gameweeks" / season / f"{week:02d}.json"


def _read(path) -> Optional[Dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _gameweek_is_final(page: Dict[str, Any]) -> bool:
    matches = page.get("matches") or []
    return bool(matches) and all(is_finished(m) for m in matches)


def _needs_refresh(page: Optional[Dict[str, Any]], now: datetime) -> bool:
    if page is None:
        return True
    if _gameweek_is_final(page):
        return False
    # an unfinished match from more than a day ago (postponed, awaiting a new date) only counts toward the 24h refresh
    upcoming = [k for k in (kickoff_utc(m) for m in page.get("matches") or [] if not is_finished(m))
                if k is not None and k >= now - timedelta(days=1)]
    if upcoming and min(upcoming) - now <= GAMEWEEK_LOOKAHEAD:
        return True
    fetched = page.get("fetched_at")
    return not fetched or now - datetime.fromisoformat(fetched) > GAMEWEEK_MAX_AGE


def _fetch_gameweek(season: str, week: int) -> Tuple[int, Optional[Dict[str, Any]]]:
    props = next_data(get_text(gameweek_url(season, week), session()))
    if not props or not props.get("matches"):
        return week, None
    page = trim_gameweek(props, season)
    write_json(_gameweek_path(season, week), page)
    return week, page


def season_gameweeks(season: str, workers: int = 4) -> Tuple[List[Dict[str, Any]], int]:
    """Every gameweek page of a season (from disk, or downloaded ``workers`` at a time); returns (pages, downloaded)."""
    now = datetime.now(timezone.utc)
    pages: Dict[int, Dict[str, Any]] = {}
    todo = []
    for week in range(1, GAMEWEEKS + 1):
        cached = _read(_gameweek_path(season, week))
        if _needs_refresh(cached, now):
            todo.append(week)
        if cached is not None:
            pages[week] = cached
    downloaded = 0
    if todo:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for week, page in pool.map(lambda w: _safe_fetch(season, w), todo):
                if page is not None:
                    pages[week] = page
                    downloaded += 1
    return [pages[w] for w in sorted(pages)], downloaded


def _safe_fetch(season: str, week: int) -> Tuple[int, Optional[Dict[str, Any]]]:
    try:
        return _fetch_gameweek(season, week)
    except Exception as exc:  # a missing page keeps the copy on disk
        logger.warning("LaLiga gameweek %s/%s unavailable: %s", season, week, exc)
        return week, None


class LaLigaProvider(BaseIngestionProvider):
    """Fixture list and results from the LaLiga gameweek pages; per-match payloads come from ``sync_laliga_match_data``."""

    raw_folder = LALIGA_PROVIDER.lower()
    workers = 4

    def fetch_fixtures(self, season: str) -> List[Dict[str, Any]]:
        if season_start_year(season) < FIRST_SEASON_YEAR:
            raise ValueError(f"La Liga starts with {FIRST_SEASON_YEAR}/{(FIRST_SEASON_YEAR + 1) % 100:02d} here; got {season}")
        pages, downloaded = season_gameweeks(season, self.workers)
        self.last_downloaded = downloaded
        fixtures = [m for page in pages for m in page["matches"]]
        fixtures.sort(key=lambda m: (m.get("week") or 0, m.get("time") or "", m.get("id") or 0))
        return fixtures

    def fetch_standings(self, season: str) -> List[Dict[str, Any]]:
        """The league table is computed from the results, like every domestic league."""
        return []

    def _stored(self, match_id: int, provider: str, kind: str) -> Optional[Dict[str, Any]]:
        return _read(match_payload_path(self.competition_key, provider, match_id, kind))

    def fetch_match_stats(self, match_id: int) -> Optional[Dict[str, Any]]:
        return self._stored(match_id, LALIGA_PROVIDER, "match")

    def fetch_match_details(self, match_id: int) -> Optional[Dict[str, Any]]:
        return self._stored(match_id, LALIGA_PROVIDER, "match")

    def fetch_match_stream(self, match_id: int) -> Optional[Dict[str, Any]]:
        return self._stored(match_id, ESPN_PROVIDER, "summary")

    def normalize_stats_record(self, raw_stats: Dict[str, Any]) -> Dict[str, Any]:
        return raw_stats

    def normalize_fixture_record(self, raw_fixture: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        home, away = raw_fixture.get("home_team") or {}, raw_fixture.get("away_team") or {}
        if not home.get("id") or not away.get("id") or not raw_fixture.get("id"):
            return None
        ko = kickoff_utc(raw_fixture)
        local = ko.astimezone(DISPLAY_TZ) if ko else None
        day_label = local.strftime("%a %d %b %Y") if local else ""
        # LaLiga lists a match whose time is not fixed yet at 00:00 Madrid time
        timed = has_kickoff_time(raw_fixture)
        time_label = local.strftime("%H:%M %Z") if timed else ""
        finished = is_finished(raw_fixture)
        return {
            "match_id": local_match_id(raw_fixture["id"]),
            "competition_id": self.competition_id,
            "season": raw_fixture["_season"],
            "gameweek": int(raw_fixture.get("week") or 1),
            "stage": "league",
            "match_date": local.date().isoformat() if local else "",
            "kickoff_label": (f"{day_label}, {time_label}" if time_label else day_label),
            "day_label": day_label,
            "time_label": time_label,
            "ground_name": raw_fixture.get("venue") or "",
            "home_id": local_team_id(home["id"]),
            "home_name": home.get("nickname") or home.get("name") or "",
            "home_abbr": home.get("shortname") or "",
            "home_logo": home.get("crest"),
            "home_score": float(raw_fixture["home_score"]) if finished else None,
            "away_id": local_team_id(away["id"]),
            "away_name": away.get("nickname") or away.get("name") or "",
            "away_abbr": away.get("shortname") or "",
            "away_logo": away.get("crest"),
            "away_score": float(raw_fixture["away_score"]) if finished else None,
            "status": "COMPLETED" if finished else "UPCOMING",
            "referee_name": next((r["name"] for r in raw_fixture.get("persons_role") or [] if r.get("role") == REFEREE_ROLE and r.get("name")), None),
            "group_name": None,
            "leg": None,
            "advancing_team_id": None,
            "advance_reason": None,
            "home_penalties": None,
            "away_penalties": None,
        }
