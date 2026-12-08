"""Ligue 1 fixtures and per-match data from the LFP public API (``ma-api.ligue1.fr``), plus the ESPN match summary.

ligue1.com loads its data from a public JSON API (no key, a browser user agent is enough). Three of its documents are
read:

* the season calendar ``/championship-calendar/1?season=<start year>``: every matchday with its match ids (28 matchdays
  in 2019/20, stopped by Covid; 38 to 2022/23; 34 from 2023/24 with 18 clubs);
* the matchday list ``/championship-matches/championship/1/game-week/<n>?season=<start year>``: per match the LFP id,
  kick-off in UTC, period (``fullTime`` once played), score and both clubs (id, names, trigram, logo);
* the match ``/championship-match/<match id>``: officials (referee first), stadium, both managers (from 2021/22),
  formation, goals, cards, substitutions and per player the Opta statistics (80 to 100 keys: passes, shots, tackles,
  saves, expected goals...), position (1 goalkeeper to 4 forward), shirt, minutes and nationality, for every season
  from 2019/20; the team totals (possession, passes, shots, corners, fouls, offsides, big chances) and xG from 2024/25.
  The stored copy drops the fan votes, videos and broadcasters (about half of the 200 KB).

A season whose matches have all finished is kept on disk for good, so closed seasons are read once.

LFP ids are strings such as ``l1_championship_match_72418`` and ``l1_championship_club_2024_13``; the club's
``shortId`` (13 for Paris Saint-Germain) is the same every season. The local store shares one integer key per match and
per team across competitions, so each is moved into a range no other feed uses: ``match_id = 8_000_000_000 + 72418``
and ``team_id = 80_000_000 + shortId``.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from src.ingest.base_provider import BaseIngestionProvider
from src.ingest.espn_soccer import ESPN_PROVIDER, session
from src.ingest.public_feeds import get_json
from src.ingest.raw_store import match_payload_path, provider_dir, write_json

logger = logging.getLogger("lfp_provider")

COMPETITION_KEY = "ligue_1"
LFP_PROVIDER = "LFP"
ESPN_LEAGUE = "fra.1"
API = "https://ma-api.ligue1.fr"
CHAMPIONSHIP = 1
MATCH_ID_OFFSET = 8_000_000_000
TEAM_ID_OFFSET = 80_000_000
FIRST_SEASON_YEAR = 2019
FIRST_XG_YEAR = 2024  # LFP team xG from 2024/25 (0 before)
DISPLAY_TZ = ZoneInfo("Europe/London")  # same clock as the other competitions' labels
FINISHED = "fullTime"
ROLE_POSITIONS = {1: "G", 2: "D", 3: "M", 4: "F"}
DROPPED_KEYS = ("votes", "videos", "broadcasters", "userOptins", "preGameQuotations", "delegates", "l1Plus")
DROPPED_SIDE_KEYS = ("assets", "bestPlayersIdsByStats", "clubWebsiteLink")


def _suffix(lfp_id: str) -> int:
    return int(str(lfp_id).rsplit("_", 1)[-1])


def local_match_id(lfp_id: str) -> int:
    return MATCH_ID_OFFSET + _suffix(lfp_id)


def local_team_id(short_id: int) -> int:
    return TEAM_ID_OFFSET + int(short_id)


def season_start_year(season: str) -> int:
    return int(season.split("_")[0])


def has_xg(season: str) -> bool:
    return season_start_year(season) >= FIRST_XG_YEAR


def calendar_url(season: str) -> str:
    return f"{API}/championship-calendar/{CHAMPIONSHIP}?season={season_start_year(season)}"


def gameweek_url(season: str, week: int) -> str:
    return f"{API}/championship-matches/championship/{CHAMPIONSHIP}/game-week/{week}?season={season_start_year(season)}"


def match_url(lfp_id: str) -> str:
    return f"{API}/championship-match/{lfp_id}"


def kickoff_utc(match: Dict[str, Any]) -> Optional[datetime]:
    raw = match.get("date")
    if not raw:
        return None
    return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc)


def has_kickoff_time(match: Dict[str, Any]) -> bool:
    """LFP sets an unscheduled match to midnight Paris time until the kick-off is fixed."""
    ko = kickoff_utc(match)
    if ko is None:
        return False
    local = ko.astimezone(ZoneInfo("Europe/Paris"))
    return not (local.hour == 0 and local.minute == 0)


def is_finished(match: Dict[str, Any]) -> bool:
    return match.get("period") == FINISHED and match.get("home_score") is not None and match.get("away_score") is not None


def _logo(identity: Dict[str, Any]) -> Optional[str]:
    logo = ((identity.get("assets") or {}).get("logo") or {})
    return logo.get("medium") or logo.get("small")


def _club_short_id(side: Dict[str, Any]) -> Optional[int]:
    """The club's season-independent number: ``shortId``, or the end of ``clubId`` (``l1_championship_club_2024_30``)
    where a list leaves ``shortId`` out."""
    identity = side.get("clubIdentity") or {}
    if identity.get("shortId") is not None:
        return int(identity["shortId"])
    club_id = side.get("clubId") or identity.get("id") or ""
    return _suffix(club_id) if club_id else None


NAME_FIXES = {"Estac Troyes": "ESTAC Troyes"}  # LFP's spelling changed between seasons


def team_name(name: Optional[str]) -> str:
    """One spelling per club across seasons: LFP writes "Stade DE Reims" in some seasons."""
    name = (name or "").replace(" DE ", " de ")
    return NAME_FIXES.get(name, name)


def _team(side: Dict[str, Any]) -> Dict[str, Any]:
    identity = side.get("clubIdentity") or {}
    return {"id": _club_short_id(side), "name": identity.get("name") or identity.get("officialName"),
            "official": identity.get("officialName"), "abbr": identity.get("trigram"), "logo": _logo(identity)}


def trim_gameweek(matches: List[Dict[str, Any]], season: str, week: int) -> List[Dict[str, Any]]:
    out = []
    for m in matches:
        # ``unknownMatch`` is set on every match before 2023/24 and does not mean the match is unknown, so it is ignored
        if not m.get("matchId"):
            continue
        home, away = m.get("home") or {}, m.get("away") or {}
        out.append({
            "id": m.get("matchId"), "period": m.get("period"), "date": m.get("date"),
            "home_score": home.get("score"), "away_score": away.get("score"),
            "home_team": _team(home), "away_team": _team(away), "week": m.get("gameWeekNumber") or week, "_season": season,
        })
    return out


def trim_match(match: Dict[str, Any]) -> Dict[str, Any]:
    """The match document without fan votes, videos, broadcasters and logos."""
    out = {k: v for k, v in match.items() if k not in DROPPED_KEYS}
    for side in ("home", "away"):
        team = dict(out.get(side) or {})
        for key in DROPPED_SIDE_KEYS:
            team.pop(key, None)
        team["players"] = {pid: {k: v for k, v in p.items() if k != "assets"} for pid, p in (team.get("players") or {}).items()}
        out[side] = team
    return out


# ---------------------------------------------------------------- moved kick-offs


def moved_kickoffs_path():
    return provider_dir(COMPETITION_KEY, LFP_PROVIDER) / "moved_kickoffs.json"


def moved_kickoffs() -> Dict[str, str]:
    """LFP id -> real kick-off (UTC ISO) of a postponed match. The matchday lists keep the original date; the match
    document's ``startDate`` has the real one but is wrong for a few matches, so a date lands here only once ESPN has
    the same match on that day (``sync_ligue1_match_data``)."""
    return read_json(moved_kickoffs_path()) or {}


def with_moved_kickoff(match: Dict[str, Any], moved: Dict[str, str]) -> Dict[str, Any]:
    return {**match, "date": moved[match["id"]]} if match.get("id") in moved else match


# ---------------------------------------------------------------- season cache


def _season_path(season: str):
    return provider_dir(COMPETITION_KEY, LFP_PROVIDER) / "seasons" / f"{season}.json"


def read_json(path) -> Optional[Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _season_is_final(page: Optional[Dict[str, Any]]) -> bool:
    matches = (page or {}).get("matches") or []
    return bool(matches) and all(is_finished(m) for m in matches)


def _season_is_over(calendar: Dict[str, Any]) -> bool:
    ends = [w.get("endDate") for w in (calendar.get("gameWeeks") or {}).values() if w.get("endDate")]
    if not ends:
        return False
    last = max(datetime.fromisoformat(e.replace("Z", "+00:00")) for e in ends)
    return (datetime.now(timezone.utc) - last).days > 30


def _unique(matches: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One entry per match id: an abandoned match replayed later (Nice-Marseille and Lyon-Marseille in 2021/22) is listed
    under both matchdays with the same id; the later listing is kept."""
    by_id: Dict[str, Dict[str, Any]] = {}
    for m in matches:
        by_id.pop(m["id"], None)
        by_id[m["id"]] = m
    return list(by_id.values())


def season_matches(season: str) -> List[Dict[str, Any]]:
    """Every league match of a season, from disk when the season is over, else downloaded (one request per matchday).

    A closed season keeps only its played matches: 2019/20 lists five matches that were never played (stopped by Covid).
    """
    cached = read_json(_season_path(season))
    if _season_is_final(cached):
        return _unique(cached["matches"])
    calendar = get_json(calendar_url(season), session())
    weeks = sorted(int(w) for w in ((calendar or {}).get("gameWeeks") or {}))
    if not weeks:
        if cached:
            logger.warning("LFP season %s unavailable; keeping the copy on disk", season)
            return cached["matches"]
        raise RuntimeError(f"LFP returned no calendar for {season}")
    matches: List[Dict[str, Any]] = []
    for week in weeks:
        data = get_json(gameweek_url(season, week), session())
        if not data or data.get("matches") is None:
            if cached:
                logger.warning("LFP %s matchday %d unavailable; keeping the copy on disk", season, week)
                return cached["matches"]
            raise RuntimeError(f"LFP returned no matches for {season} matchday {week}")
        matches.extend(trim_gameweek(data["matches"], season, week))
    matches = _unique(matches)
    if _season_is_over(calendar or {}):
        dropped = [m["id"] for m in matches if not is_finished(m)]
        if dropped:
            logger.info("LFP %s: %d matches never played, left out: %s", season, len(dropped), dropped)
        matches = [m for m in matches if is_finished(m)]
    page = {"fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "matches": matches}
    write_json(_season_path(season), page)
    return matches


class LFPProvider(BaseIngestionProvider):
    """Fixture list and results from the LFP API; per-match payloads come from ``sync_ligue1_match_data``."""

    raw_folder = LFP_PROVIDER.lower()

    def fetch_fixtures(self, season: str) -> List[Dict[str, Any]]:
        if season_start_year(season) < FIRST_SEASON_YEAR:
            raise ValueError(f"Ligue 1 starts with {FIRST_SEASON_YEAR}/{(FIRST_SEASON_YEAR + 1) % 100:02d} here; got {season}")
        moved = moved_kickoffs()
        fixtures = [with_moved_kickoff(m, moved) for m in season_matches(season)]
        fixtures.sort(key=lambda m: (m.get("week") or 0, m.get("date") or "", m.get("id") or ""))
        return fixtures

    def fetch_standings(self, season: str) -> List[Dict[str, Any]]:
        """The league table is computed from the results, like every domestic league."""
        return []

    def _stored(self, match_id: int, provider: str, kind: str) -> Optional[Dict[str, Any]]:
        return read_json(match_payload_path(self.competition_key, provider, match_id, kind))

    def fetch_match_stats(self, match_id: int) -> Optional[Dict[str, Any]]:
        return self._stored(match_id, LFP_PROVIDER, "match")

    def fetch_match_details(self, match_id: int) -> Optional[Dict[str, Any]]:
        return self._stored(match_id, LFP_PROVIDER, "match")

    def fetch_match_stream(self, match_id: int) -> Optional[Dict[str, Any]]:
        return self._stored(match_id, ESPN_PROVIDER, "summary")

    def normalize_stats_record(self, raw_stats: Dict[str, Any]) -> Dict[str, Any]:
        return raw_stats

    def normalize_fixture_record(self, raw_fixture: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        home, away = raw_fixture.get("home_team") or {}, raw_fixture.get("away_team") or {}
        if home.get("id") is None or away.get("id") is None or not raw_fixture.get("id"):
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
            "ground_name": "",  # the stadium is in the match document, filled by sync_ligue1_match_data
            "home_id": local_team_id(home["id"]),
            "home_name": team_name(home.get("name")),
            "home_abbr": home.get("abbr") or "",
            "home_logo": home.get("logo"),
            "home_score": float(raw_fixture["home_score"]) if finished else None,
            "away_id": local_team_id(away["id"]),
            "away_name": team_name(away.get("name")),
            "away_abbr": away.get("abbr") or "",
            "away_logo": away.get("logo"),
            "away_score": float(raw_fixture["away_score"]) if finished else None,
            "status": "COMPLETED" if finished else "UPCOMING",
            "referee_name": None,  # from the LFP match document, filled by sync_ligue1_match_data
            "group_name": None,
            "leg": None,
            "advancing_team_id": None,
            "advance_reason": None,
            "home_penalties": None,
            "away_penalties": None,
        }


def fetch_match(lfp_id: str) -> Optional[Dict[str, Any]]:
    data = get_json(match_url(lfp_id), session())
    return trim_match(data) if data and data.get("id") else None
