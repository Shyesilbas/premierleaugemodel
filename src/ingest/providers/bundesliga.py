"""Bundesliga fixtures from the official DFL feed behind bundesliga.com, plus the ESPN match summary.

Two public, keyless JSON feeds are combined, each for what it does best:

* DFL (``wapp.bapi.bundesliga.com``): the season's fixture list and results (from 2017/18), the referee and stadium of
  every match (matchday feed), per-match team statistics
  (xG from 2021/22, corners, offsides, fouls, shots on/off target, passes, possession, distance, sprints, tackles won,
  DFL's pre-match win probability from 2022/23) and the lineup with formation and head coach.
* ESPN (``site.api.espn.com``, league ``ger.1``): cards, saves, total shots, the event list (goals, cards,
  substitutions), per-player basics, venue, attendance and, for recent matches, DraftKings opening and closing odds.

DFL ids are strings such as ``DFL-MAT-J043GB`` (match) and ``DFL-CLU-00000G`` (club) whose suffix is a base-36 number.
The local store shares one integer key per match and per team across competitions, so they are shifted into ranges
no other feed uses: ``match_id = 3_000_000_000 + base36(suffix)``, ``team_id = 30_000_000 + base36(suffix)``.
"""

from __future__ import annotations

import json
import logging
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

import requests

from src.ingest.base_provider import BaseIngestionProvider
from src.ingest.raw_store import match_payload_path

logger = logging.getLogger("bundesliga_provider")

DFL_PROVIDER = "DFL"
ESPN_PROVIDER = "ESPN"
DFL_COMPETITION_ID = "DFL-COM-000001"
DFL_BASE = "https://wapp.bapi.bundesliga.com"
ESPN_BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer/ger.1"
MATCH_ID_OFFSET = 3_000_000_000
TEAM_ID_OFFSET = 30_000_000
FIRST_SEASON_YEAR = 2017  # earliest season the DFL feed serves
_SEASON_ANCHOR = ("0001K3", 2019)  # DFL-SEA-0001K3 is 2019/20; later seasons count up in base 36
DISPLAY_TZ = ZoneInfo("Europe/London")  # same clock as the Premier League and UEFA labels
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
TIMEOUT = 20
RETRIES = 4


def _base36(value: int, width: int = 6) -> str:
    digits = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    out = ""
    while value:
        value, rem = divmod(value, 36)
        out = digits[rem] + out
    return out.rjust(width, "0")


def _suffix_number(dfl_id: str) -> int:
    return int(dfl_id.rsplit("-", 1)[-1], 36)


def local_match_id(dfl_match_id: str) -> int:
    return MATCH_ID_OFFSET + _suffix_number(dfl_match_id)


def local_team_id(dfl_club_id: str) -> int:
    return TEAM_ID_OFFSET + _suffix_number(dfl_club_id)


def season_start_year(season: str) -> int:
    """'2026_27' -> 2026."""
    return int(season.split("_")[0])


def season_label(start_year: int) -> str:
    return f"{start_year}_{(start_year + 1) % 100:02d}"


def dfl_season_id(season: str) -> str:
    year = season_start_year(season)
    if year < FIRST_SEASON_YEAR:
        raise ValueError(f"The DFL feed starts with {FIRST_SEASON_YEAR}/{(FIRST_SEASON_YEAR + 1) % 100:02d}; got {season}")
    anchor, anchor_year = _SEASON_ANCHOR
    return f"DFL-SEA-{_base36(int(anchor, 36) + year - anchor_year)}"


def get_json(url: str, session: Optional[requests.Session] = None) -> Any:
    """GET with a browser user agent; retries 429 and 5xx with backoff. 404 returns None."""
    http = session or requests
    for attempt in range(RETRIES):
        try:
            response = http.get(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}, timeout=TIMEOUT)
        except requests.RequestException as exc:
            if attempt == RETRIES - 1:
                raise
            logger.debug("Retrying %s after %s", url, exc)
            time.sleep(2 ** attempt)
            continue
        if response.status_code == 404:
            return None
        if response.status_code == 429 or response.status_code >= 500:
            if attempt == RETRIES - 1:
                response.raise_for_status()
            time.sleep(2 ** (attempt + 1))
            continue
        response.raise_for_status()
        return response.json()
    return None


def dfl_matches_url(season: str) -> str:
    return f"{DFL_BASE}/all/{DFL_COMPETITION_ID}/seasons/{dfl_season_id(season)}/matches.json"


def dfl_match_url(fixture: Dict[str, Any], kind: str) -> str:
    """kind: 'stats' or 'lineup'."""
    return (f"{DFL_BASE}/all/{DFL_COMPETITION_ID}/seasons/{fixture['dflDatalibrarySeasonId']}/matchdays/"
            f"{fixture['dflDatalibraryMatchdayId']}/{fixture['matchId']}/{kind}.json")


def dfl_matchday_url(season_id: str, matchday_id: str) -> str:
    """One matchday of the English feed: per match the referee (``referee.firstName``/``lastName``) and ``stadiumName``."""
    return f"{DFL_BASE}/en/{DFL_COMPETITION_ID}/seasons/{season_id}/matchdays/{matchday_id}.json"


def referee_name(entry: Dict[str, Any]) -> Optional[str]:
    """Full name without academic titles ('Dr. Felix Brych' -> 'Felix Brych'), as UEFA and the other feeds spell it."""
    ref = entry.get("referee") or {}
    first = re.sub(r"^(?:(?:Dr|Prof)\.\s*)+", "", (ref.get("firstName") or "").strip())
    full = " ".join(part for part in (first, ref.get("lastName")) if part).strip()
    return full or (ref.get("displayName") or "").strip() or None


def espn_scoreboard_url(day: str) -> str:
    """day: YYYYMMDD. ESPN keys its soccer scoreboard by US Eastern date, which equals the UTC date for European kick-offs."""
    return f"{ESPN_BASE}/scoreboard?dates={day}"


def espn_summary_url(event_id: str) -> str:
    return f"{ESPN_BASE}/summary?event={event_id}"


def is_finished(fixture: Dict[str, Any]) -> bool:
    score = (fixture.get("score") or {})
    return fixture.get("matchStatus") == "FINAL_WHISTLE" and (score.get("home") or {}).get("fulltime") is not None


def kickoff_utc(fixture: Dict[str, Any]) -> Optional[datetime]:
    """Scheduled kick-off (the feed's ``kickOff`` is the actual whistle, often a few minutes later)."""
    raw = fixture.get("plannedKickOff") or fixture.get("kickOff")
    if not raw:
        return None
    return datetime.strptime(raw, "%Y-%m-%dT%H:%M:%S%z").astimezone(timezone.utc)


class BundesligaProvider(BaseIngestionProvider):
    """Fixture list and results from the DFL feed; the per-match payloads are fetched by ``sync_bundesliga_match_data``."""

    raw_folder = DFL_PROVIDER.lower()

    def fetch_fixtures(self, season: str) -> List[Dict[str, Any]]:
        data = get_json(dfl_matches_url(season)) or {}
        fixtures = []
        for fixture in data.values():
            fixtures.append({**fixture, "_season": season})
        fixtures.sort(key=lambda f: (f.get("matchday") or 0, f.get("plannedKickOff") or "", f.get("matchId")))
        return fixtures

    def fetch_standings(self, season: str) -> List[Dict[str, Any]]:
        """The league table is computed from the results, like every domestic league."""
        return []

    def _stored(self, match_id: int, provider: str, kind: str) -> Optional[Dict[str, Any]]:
        path = match_payload_path(self.competition_key, provider, match_id, kind)
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def fetch_match_stats(self, match_id: int) -> Optional[Dict[str, Any]]:
        return self._stored(match_id, DFL_PROVIDER, "stats")

    def fetch_match_details(self, match_id: int) -> Optional[Dict[str, Any]]:
        return self._stored(match_id, DFL_PROVIDER, "lineup")

    def fetch_match_stream(self, match_id: int) -> Optional[Dict[str, Any]]:
        return self._stored(match_id, ESPN_PROVIDER, "summary")

    def normalize_stats_record(self, raw_stats: Dict[str, Any]) -> Dict[str, Any]:
        return raw_stats

    def normalize_fixture_record(self, raw_fixture: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        teams = raw_fixture.get("teams") or {}
        home, away = teams.get("home") or {}, teams.get("away") or {}
        if not home.get("dflDatalibraryClubId") or not away.get("dflDatalibraryClubId"):
            return None
        ko = kickoff_utc(raw_fixture)
        local = ko.astimezone(DISPLAY_TZ) if ko else None
        day_label = local.strftime("%a %d %b %Y") if local else ""
        time_label = local.strftime("%H:%M %Z") if local and raw_fixture.get("matchDateFixed") else ""
        finished = is_finished(raw_fixture)
        score = raw_fixture.get("score") or {}
        return {
            "match_id": local_match_id(raw_fixture["matchId"]),
            "competition_id": self.competition_id,
            "season": raw_fixture["_season"],
            "gameweek": int(raw_fixture.get("matchday") or 1),
            "stage": "league",
            "match_date": local.date().isoformat() if local else "",
            "kickoff_label": (f"{day_label}, {time_label}" if time_label else day_label),
            "day_label": day_label,
            "time_label": time_label,
            "ground_name": "",
            "home_id": local_team_id(home["dflDatalibraryClubId"]),
            "home_name": home.get("nameFull") or home.get("nameShort") or "",
            "home_abbr": home.get("threeLetterCode") or "",
            "home_logo": home.get("logoUrl"),
            "home_score": float(score["home"]["fulltime"]) if finished else None,
            "away_id": local_team_id(away["dflDatalibraryClubId"]),
            "away_name": away.get("nameFull") or away.get("nameShort") or "",
            "away_abbr": away.get("threeLetterCode") or "",
            "away_logo": away.get("logoUrl"),
            "away_score": float(score["away"]["fulltime"]) if finished else None,
            "status": "COMPLETED" if finished else "UPCOMING",
            "referee_name": None,
            "group_name": None,
            "leg": None,
            "advancing_team_id": None,
            "advance_reason": None,
            "home_penalties": None,
            "away_penalties": None,
        }
