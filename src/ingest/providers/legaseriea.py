"""Serie A fixtures and per-match data from the Lega Serie A public API, plus the ESPN match summary (``espn_soccer``).

legaseriea.it is a Next.js site that loads its data from a public JSON API (``api-sdp.legaseriea.it``; no key, a
browser user agent is enough). Three of its documents are read:

* the season's matches ``/seasons/<season id>/matches`` (one request returns all 380): per match the Lega id, kick-off
  in UTC (``isUnknownKickOffTime`` until the time is fixed), status, score, both clubs (id, names, logo), the stadium
  and the matchday. This is the fixture master for every season from 2019/20.
* the match team statistics ``/seasons/<sid>/match/<mid>/teamstats``: Opta-style totals under ``statsId`` keys
  (``corners``, ``fouls``, ``saves``, ``offsides``, ``shots``...) for every season; throw-ins from 2023/24 and xG from
  2024/25 (earlier seasons carry those keys as 0, read as missing).
* the lineups ``/seasons/<sid>/matches/<mid>/lineups``: formation, starters and bench with the role (goalkeeper,
  defender, midfielder, forward), captain, nationality and the substitutions; the head coach from 2023/24.

The Lega API names no referee, so the referee comes from ESPN (from 2022/23) or the Transfermarkt matchday pages
(``transfermarkt_referees``, the seasons before).

A season whose matches have all finished is kept on disk for good, so closed seasons are read once; the current
season's list is one request per run.

Lega ids are 32-hex-digit strings; the local store shares one integer key per match and per team across competitions,
so each is folded into a range no other feed uses: ``match_id = 7_000_000_000 + hex % 10**9`` and
``team_id = 70_000_000 + hex % 10**7`` (stable: Lega keeps a club's id across seasons).
"""

from __future__ import annotations

import json
import logging
import re
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote
from zoneinfo import ZoneInfo

from src.ingest.base_provider import BaseIngestionProvider
from src.ingest.espn_soccer import ESPN_PROVIDER, session
from src.ingest.public_feeds import get_json
from src.ingest.raw_store import match_payload_path, provider_dir, write_json

logger = logging.getLogger("legaseriea_provider")

COMPETITION_KEY = "serie_a"
LEGA_PROVIDER = "LEGASERIEA"
ESPN_LEAGUE = "ita.1"
API = "https://api-sdp.legaseriea.it/v1/serie-a/football"
MEDIA = "https://media-sdp.legaseriea.it"
COMPETITION_ID = "serie-a::Football_Competition::ec93b94f74294dc98ab5bcfd67fc0d88"
MATCH_ID_OFFSET = 7_000_000_000
TEAM_ID_OFFSET = 70_000_000
FIRST_SEASON_YEAR = 2019
FIRST_THROW_IN_YEAR = 2023  # throw-ins and the head coach from 2023/24
FIRST_XG_YEAR = 2024  # Lega xG from 2024/25
DISPLAY_TZ = ZoneInfo("Europe/London")  # same clock as the Premier League, UEFA, Bundesliga and La Liga labels
FINISHED = "FINISHED"
ROLE_POSITIONS = {1: "G", 2: "D", 3: "M", 4: "F"}
HEAD_COACH_ROLE = 101


def _hex(lega_id: str) -> int:
    return int(str(lega_id).rsplit("::", 1)[-1], 16)


def local_match_id(lega_id: str) -> int:
    return MATCH_ID_OFFSET + _hex(lega_id) % 1_000_000_000


def local_team_id(lega_id: str) -> int:
    return TEAM_ID_OFFSET + _hex(lega_id) % 10_000_000


def season_start_year(season: str) -> int:
    return int(season.split("_")[0])


def season_name(season: str) -> str:
    """'2019_20' -> '2019/2020' (the API's ``seasonName``)."""
    start = season_start_year(season)
    return f"{start}/{start + 1}"


def has_throw_ins(season: str) -> bool:
    return season_start_year(season) >= FIRST_THROW_IN_YEAR


def has_xg(season: str) -> bool:
    return season_start_year(season) >= FIRST_XG_YEAR


def _q(value: str) -> str:
    return quote(value, safe="")


def seasons_url() -> str:
    return f"{API}/competitions/{_q(COMPETITION_ID)}/seasons?locale=en-US"


def season_matches_url(season_id: str) -> str:
    return f"{API}/seasons/{_q(season_id)}/matches?matchDayId=&locale=en-US"


def teamstats_url(season_id: str, match_id: str) -> str:
    return f"{API}/seasons/{_q(season_id)}/match/{_q(match_id)}/teamstats?locale=en-US"


def lineups_url(season_id: str, match_id: str) -> str:
    return f"{API}/seasons/{_q(season_id)}/matches/{_q(match_id)}/lineups?locale=en-US"


def media_url(path: Optional[str]) -> Optional[str]:
    return f"{MEDIA}/{path.lstrip('/')}" if path else None


def kickoff_utc(match: Dict[str, Any]) -> Optional[datetime]:
    raw = match.get("matchDateUtc")
    if not raw:
        return None
    return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc)


def has_kickoff_time(match: Dict[str, Any]) -> bool:
    return kickoff_utc(match) is not None and not match.get("isUnknownKickOffTime")


def is_finished(match: Dict[str, Any]) -> bool:
    return match.get("status") == FINISHED and match.get("home_score") is not None and match.get("away_score") is not None


def _gameweek(match_set: Dict[str, Any]) -> Optional[int]:
    index = match_set.get("index")
    if isinstance(index, int) and 1 <= index <= 38:
        return index
    for text in (match_set.get("shortName"), match_set.get("name")):
        found = re.search(r"\d+", str(text or ""))
        if found:
            return int(found.group(0))
    return None


def _team(team: Dict[str, Any]) -> Dict[str, Any]:
    return {"id": team.get("teamId"), "name": team.get("shortName") or team.get("officialName") or team.get("mediaName"),
            "official": team.get("officialName"), "abbr": team.get("acronymName"),
            "logo": media_url((team.get("imagery") or {}).get("teamLogo"))}


def _score(value: Any) -> Optional[int]:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def trim_season(matches: List[Dict[str, Any]], season: str, season_id: str) -> Dict[str, Any]:
    """The league matches of a season (the main stage only: 2022/23 also lists the Spezia-Verona relegation play-off)."""
    stages = Counter((m.get("matchSet") or {}).get("stageId") for m in matches)
    main_stage = stages.most_common(1)[0][0] if stages else None
    out = []
    for m in matches:
        match_set = m.get("matchSet") or {}
        if match_set.get("stageId") != main_stage:
            continue
        out.append({
            "id": m.get("matchId"), "status": m.get("status"), "date": m.get("matchDateUtc"),
            "matchDateUtc": m.get("matchDateUtc"), "isUnknownKickOffTime": bool(m.get("isUnknownKickOffTime")),
            "home_score": _score(m.get("providerHomeScore") if m.get("providerHomeScore") is not None else m.get("homeScorePush")),
            "away_score": _score(m.get("providerAwayScore") if m.get("providerAwayScore") is not None else m.get("awayScorePush")),
            "home_team": _team(m.get("home") or {}), "away_team": _team(m.get("away") or {}),
            "venue": (m.get("stadiumName") or "").title() or None, "city": m.get("cityName"),
            "week": _gameweek(match_set), "_season": season, "_season_id": season_id,
        })
    return {"season_id": season_id, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "matches": out}


def _player(p: Dict[str, Any], started: bool) -> Dict[str, Any]:
    subs = [e for e in p.get("events") or [] if str(e.get("type") or "").startswith("substitution")]
    return {
        "shirt": str(p.get("bibNumber") or ""), "name": p.get("shortName") or p.get("shirtName") or p.get("displayName"),
        "position": ROLE_POSITIONS.get(p.get("role")), "captain": bool(p.get("isCaptain")),
        "nationality": p.get("nationality"), "started": started,
        "substitutions": [{"type": e.get("type"), "minute": e.get("time"), "added": e.get("additionalTime")} for e in subs],
    }


def trim_lineups(lineups: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not lineups:
        return None
    out: Dict[str, Any] = {}
    for side in ("home", "away"):
        team = lineups.get(side) or {}
        staff = team.get("staff") or []
        head = next((s for s in staff if s.get("role") == HEAD_COACH_ROLE), None)
        out[side] = {
            "formation": team.get("tacticalFormation"),
            "coach": (head.get("shortName") or head.get("displayName")) if head else None,
            "players": [_player(p, True) for p in team.get("fielded") or []] + [_player(p, False) for p in team.get("benched") or []],
        }
    if not any(out[s]["players"] for s in out):
        return None
    return out


def trim_teamstats(teamstats: Optional[Dict[str, Any]]) -> Optional[Dict[str, Dict[str, float]]]:
    stats = (teamstats or {}).get("stats") or []
    if not stats:
        return None
    out: Dict[str, Dict[str, float]] = {"home": {}, "away": {}}
    for s in stats:
        key = s.get("statsId")
        if not key:
            continue
        for side, field in (("home", "statsValueHome"), ("away", "statsValueAway")):
            try:
                out[side][key] = float(s.get(field))
            except (TypeError, ValueError):
                continue
    return out


# ---------------------------------------------------------------- season cache


def _season_path(season: str):
    return provider_dir(COMPETITION_KEY, LEGA_PROVIDER) / "seasons" / f"{season}.json"


def _seasons_index_path():
    return provider_dir(COMPETITION_KEY, LEGA_PROVIDER) / "seasons_index.json"


def read_json(path) -> Optional[Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def season_id_for(season: str) -> str:
    """Lega's season id, from the seasons list (downloaded once, again only when a new season is not in it)."""
    wanted = season_name(season)
    for attempt in range(2):
        index = None if attempt else read_json(_seasons_index_path())
        if index is None:
            data = get_json(seasons_url(), session()) or {}
            index = {s.get("seasonName"): s.get("seasonId") for s in data.get("seasons") or [] if s.get("seasonId")}
            write_json(_seasons_index_path(), index)
        if index.get(wanted):
            return index[wanted]
    raise ValueError(f"Lega Serie A lists no season {wanted}")


def _season_is_final(page: Optional[Dict[str, Any]]) -> bool:
    matches = (page or {}).get("matches") or []
    return bool(matches) and all(is_finished(m) for m in matches)


def season_matches(season: str) -> List[Dict[str, Any]]:
    """Every league match of a season, from disk when the season is over, else downloaded (one request)."""
    cached = read_json(_season_path(season))
    if _season_is_final(cached):
        return cached["matches"]
    season_id = (cached or {}).get("season_id") or season_id_for(season)
    data = get_json(season_matches_url(season_id), session())
    if not data or not data.get("matches"):
        if cached:
            logger.warning("Lega Serie A season %s unavailable; keeping the copy on disk", season)
            return cached["matches"]
        raise RuntimeError(f"Lega Serie A returned no matches for {season}")
    page = trim_season(data["matches"], season, season_id)
    write_json(_season_path(season), page)
    return page["matches"]


class LegaSerieAProvider(BaseIngestionProvider):
    """Fixture list and results from the Lega Serie A API; per-match payloads come from ``sync_seriea_match_data``."""

    raw_folder = LEGA_PROVIDER.lower()

    def fetch_fixtures(self, season: str) -> List[Dict[str, Any]]:
        if season_start_year(season) < FIRST_SEASON_YEAR:
            raise ValueError(f"Serie A starts with {FIRST_SEASON_YEAR}/{(FIRST_SEASON_YEAR + 1) % 100:02d} here; got {season}")
        fixtures = list(season_matches(season))
        fixtures.sort(key=lambda m: (m.get("week") or 0, m.get("matchDateUtc") or "", m.get("id") or ""))
        return fixtures

    def fetch_standings(self, season: str) -> List[Dict[str, Any]]:
        """The league table is computed from the results, like every domestic league."""
        return []

    def _stored(self, match_id: int, provider: str, kind: str) -> Optional[Dict[str, Any]]:
        return read_json(match_payload_path(self.competition_key, provider, match_id, kind))

    def fetch_match_stats(self, match_id: int) -> Optional[Dict[str, Any]]:
        return self._stored(match_id, LEGA_PROVIDER, "match")

    def fetch_match_details(self, match_id: int) -> Optional[Dict[str, Any]]:
        return self._stored(match_id, LEGA_PROVIDER, "match")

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
        time_label = local.strftime("%H:%M %Z") if (local and has_kickoff_time(raw_fixture)) else ""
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
            "home_name": home.get("name") or "",
            "home_abbr": home.get("abbr") or "",
            "home_logo": home.get("logo"),
            "home_score": float(raw_fixture["home_score"]) if finished else None,
            "away_id": local_team_id(away["id"]),
            "away_name": away.get("name") or "",
            "away_abbr": away.get("abbr") or "",
            "away_logo": away.get("logo"),
            "away_score": float(raw_fixture["away_score"]) if finished else None,
            "status": "COMPLETED" if finished else "UPCOMING",
            "referee_name": None,  # ESPN or Transfermarkt, filled by sync_seriea_match_data
            "group_name": None,
            "leg": None,
            "advancing_team_id": None,
            "advance_reason": None,
            "home_penalties": None,
            "away_penalties": None,
        }
