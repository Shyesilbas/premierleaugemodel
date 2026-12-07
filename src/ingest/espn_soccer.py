"""ESPN soccer feed shared by the national leagues that pair it with an official league feed (Bundesliga, La Liga).

ESPN (``site.api.espn.com``, league codes such as ``ger.1`` and ``esp.1``; public, no key) has, per match, 28 team
statistics, the rosters with per-player basics (goals, assists, shots, cards, fouls, saves), the key events, venue,
attendance and for recent matches DraftKings 1X2 and over/under odds. It has no stable link to the league's own match
ids, so its events are paired with the league's fixtures day by day: kick-off within three hours and the same final
score, club names break ties; a second pass pairs what is left by club names alone when both names match closely (a
result changed at the table keeps the score played in the league feed but the awarded one at ESPN).

Every league passes its fixtures here in one neutral shape (``PairingFixture``: local match id, kick-off, club names,
final score), so this module knows nothing of DFL or LaLiga ids.

Files (under ``data/competitions/<key>/raw/espn/``): ``scoreboard/<YYYYMMDD>.json`` (a day whose events all finished,
kept for good), ``matches/<match id>_summary.json`` (the trimmed match summary), ``event_map.json`` (local match id ->
ESPN event id).
"""

from __future__ import annotations

import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import requests

from src.ingest.club_names import club_similarity
from src.ingest.public_feeds import get_json
from src.ingest.raw_store import match_payload_path, provider_dir, write_json

logger = logging.getLogger("espn_soccer")

ESPN_PROVIDER = "ESPN"
ESPN_SITE = "https://site.api.espn.com/apis/site/v2/sports/soccer"
PAIRING_WINDOW = timedelta(hours=3)
UNTIMED_WINDOW = timedelta(hours=30)  # a day-only kick-off (00:00 UTC of the match day)
NAME_ONLY_MIN_SIMILARITY = 0.9  # both clubs, for pairing a match whose score differs between the feeds
_local = threading.local()


@dataclass(frozen=True)
class PairingFixture:
    """A finished league match as the pairing needs it."""

    match_id: int
    kickoff: Optional[datetime]
    home: str
    away: str
    home_score: Optional[int]
    away_score: Optional[int]
    timed: bool = True  # False: the feed gives only the day, so any ESPN event of that day may match


def session() -> requests.Session:
    """One HTTP session per worker thread."""
    if not hasattr(_local, "session"):
        _local.session = requests.Session()
    return _local.session


def scoreboard_url(league: str, day: str) -> str:
    """day: YYYYMMDD. ESPN keys its soccer scoreboard by US Eastern date, which equals the UTC date for European kick-offs;
    a date range is refused (HTTP 400), so it is read one day at a time."""
    return f"{ESPN_SITE}/{league}/scoreboard?dates={day}"


def summary_url(league: str, event_id: str) -> str:
    return f"{ESPN_SITE}/{league}/summary?event={event_id}"


def read_json(path) -> Optional[Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


# ---------------------------------------------------------------- summary


def trim_summary(summary: Dict[str, Any]) -> Dict[str, Any]:
    """Keep the fields the app reads (about a third of the response)."""
    comp = ((summary.get("header") or {}).get("competitions") or [{}])[0]
    competitors = [
        {"homeAway": c.get("homeAway"), "team_id": (c.get("team") or {}).get("id"), "team": (c.get("team") or {}).get("displayName"),
         "score": c.get("score"), "winner": c.get("winner")}
        for c in comp.get("competitors") or []
    ]
    teams = [
        {"homeAway": t.get("homeAway"), "team_id": (t.get("team") or {}).get("id"), "team": (t.get("team") or {}).get("displayName"),
         "statistics": {s["name"]: s.get("displayValue") for s in t.get("statistics") or [] if s.get("name")}}
        for t in (summary.get("boxscore") or {}).get("teams") or []
    ]
    rosters = []
    for roster in summary.get("rosters") or []:
        players = []
        for p in roster.get("roster") or []:
            athlete = p.get("athlete") or {}
            players.append({
                "id": athlete.get("id"), "name": athlete.get("displayName"), "jersey": p.get("jersey"),
                "position": (p.get("position") or {}).get("abbreviation"), "starter": p.get("starter"),
                "subbedIn": bool(p.get("subbedIn")), "subbedOut": bool(p.get("subbedOut")),
                "formationPlace": p.get("formationPlace"),
                "stats": {s["name"]: s.get("value") for s in p.get("stats") or [] if s.get("name")},
            })
        rosters.append({"homeAway": roster.get("homeAway"), "team_id": (roster.get("team") or {}).get("id"),
                        "formation": roster.get("formation"), "players": players})
    events = []
    for event in summary.get("keyEvents") or []:
        events.append({
            "type": (event.get("type") or {}).get("type") or (event.get("type") or {}).get("text"),
            "text": (event.get("type") or {}).get("text"), "clock": (event.get("clock") or {}).get("displayValue"),
            "seconds": (event.get("clock") or {}).get("value"), "period": (event.get("period") or {}).get("number"),
            "team_id": (event.get("team") or {}).get("id"), "scoring": bool(event.get("scoringPlay")),
            "penalty": bool(event.get("penaltyKick")), "own_goal": bool(event.get("ownGoal")),
            "red": bool(event.get("redCard")), "yellow": bool(event.get("yellowCard")),
            "participants": [{"id": (x.get("athlete") or {}).get("id"), "name": (x.get("athlete") or {}).get("displayName")}
                             for x in event.get("participants") or []],
            "description": event.get("text"),
        })
    game = summary.get("gameInfo") or {}
    pick = (summary.get("pickcenter") or [None])[0] or {}
    return {
        "event_id": ((summary.get("header") or {}).get("id")),
        "date": comp.get("date"),
        "competitors": competitors,
        "teams": teams,
        "rosters": rosters,
        "events": events,
        "venue": ((game.get("venue") or {}).get("fullName")),
        "city": (((game.get("venue") or {}).get("address") or {}).get("city")),
        "attendance": game.get("attendance"),
        "referee": next((o.get("fullName") or o.get("displayName") for o in game.get("officials") or [] if o.get("order") == 1), None),
        "odds": {
            "provider": (pick.get("provider") or {}).get("name"),
            "moneyline": pick.get("moneyline"),
            "total": pick.get("total"),
            "overUnder": pick.get("overUnder"),
        } if pick else None,
    }


def fetch_summary(competition_key: str, league: str, match_id: int, event_id: str) -> Tuple[int, str, bool]:
    """Download, trim and store one match summary; the result tuple is what ``run_parallel`` counts."""
    payload = get_json(summary_url(league, event_id), session())
    usable = isinstance(payload, dict) and bool((payload.get("boxscore") or {}).get("teams"))
    if usable:
        write_json(match_payload_path(competition_key, ESPN_PROVIDER, match_id, "summary"), trim_summary(payload))
    return match_id, "summary", usable


def run_parallel(tasks: List[Tuple[Any, ...]], workers: int) -> Tuple[int, int]:
    """Run ``(fn, *args)`` tasks returning ``(id, kind, usable)``; returns (usable, failed)."""
    done = failed = 0
    if not tasks:
        return done, failed
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(fn, *args) for fn, *args in tasks]
        for i, future in enumerate(as_completed(futures), 1):
            try:
                _, _, usable = future.result()
                done += int(usable)
                failed += int(not usable)
            except Exception as exc:  # one bad response must not stop the season
                failed += 1
                logger.warning("Download failed: %s", exc)
            if i % 200 == 0:
                logger.info("  %d / %d downloads", i, len(tasks))
    return done, failed


# ---------------------------------------------------------------- pairing


def scoreboard_events(competition_key: str, league: str, day: str) -> List[Dict[str, Any]]:
    """ESPN events of one day, cached once every event of that day has finished."""
    path = provider_dir(competition_key, ESPN_PROVIDER) / "scoreboard" / f"{day}.json"
    cached = read_json(path)
    if cached is not None:
        return cached
    data = get_json(scoreboard_url(league, day), session()) or {}
    events = []
    for event in data.get("events") or []:
        comp = (event.get("competitions") or [{}])[0]
        sides = {c.get("homeAway"): c for c in comp.get("competitors") or []}
        if "home" not in sides or "away" not in sides:
            continue
        events.append({
            "id": event["id"], "date": event.get("date"),
            "finished": ((event.get("status") or {}).get("type") or {}).get("completed", False),
            "home": (sides["home"].get("team") or {}).get("displayName"), "home_id": (sides["home"].get("team") or {}).get("id"),
            "away": (sides["away"].get("team") or {}).get("displayName"), "away_id": (sides["away"].get("team") or {}).get("id"),
            "home_score": sides["home"].get("score"), "away_score": sides["away"].get("score"),
        })
    if events and all(e["finished"] for e in events):
        write_json(path, events)
    return events


def _event_time(event: Dict[str, Any]) -> Optional[datetime]:
    raw = event.get("date")
    if not raw:
        return None
    return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc)


def _score(value: Any) -> Optional[int]:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def pair_events(fixtures: Iterable[PairingFixture], events: List[Dict[str, Any]]) -> Dict[int, str]:
    """local match id -> ESPN event id for one day (see the module docstring for the rules)."""
    candidates: List[Tuple[bool, float, float, int, str]] = []
    for event in events:
        when = _event_time(event)
        for fixture in fixtures:
            window = PAIRING_WINDOW if fixture.timed else UNTIMED_WINDOW
            if when is None or fixture.kickoff is None or abs(fixture.kickoff - when) > window:
                continue
            same_score = (_score(event["home_score"]), _score(event["away_score"])) == (fixture.home_score, fixture.away_score)
            home = club_similarity(event["home"] or "", fixture.home)
            away = club_similarity(event["away"] or "", fixture.away)
            candidates.append((same_score, home, away, fixture.match_id, event["id"]))
    result: Dict[int, str] = {}
    used = set()

    def take(rows) -> None:
        for _, home, away, match_id, event_id in sorted(rows, key=lambda r: -(r[1] + r[2])):
            if match_id in result or event_id in used:
                continue
            result[match_id] = event_id
            used.add(event_id)

    take([c for c in candidates if c[0]])
    take([c for c in candidates if not c[0] and min(c[1], c[2]) >= NAME_ONLY_MIN_SIMILARITY])
    return result


def event_map_path(competition_key: str):
    return provider_dir(competition_key, ESPN_PROVIDER) / "event_map.json"


def load_event_map(competition_key: str) -> Dict[str, str]:
    return read_json(event_map_path(competition_key)) or {}


def pair_finished(competition_key: str, league: str, finished: List[PairingFixture], event_map: Dict[str, str], workers: int) -> int:
    """Fill ``event_map`` for finished matches not paired yet and save it; returns how many stay unpaired."""
    by_day: Dict[str, List[PairingFixture]] = {}
    for fixture in finished:
        if str(fixture.match_id) not in event_map and fixture.kickoff is not None:
            by_day.setdefault(fixture.kickoff.strftime("%Y%m%d"), []).append(fixture)
    if not by_day:
        return 0

    def safe(day: str) -> List[Dict[str, Any]]:
        try:
            return scoreboard_events(competition_key, league, day)
        except Exception as exc:
            logger.warning("ESPN scoreboard %s unavailable: %s", day, exc)
            return []

    with ThreadPoolExecutor(max_workers=workers) as pool:
        days = dict(zip(by_day, pool.map(safe, list(by_day))))
    unpaired = 0
    for day, fixtures in by_day.items():
        pairs = pair_events(fixtures, days.get(day) or [])
        for match_id, event_id in pairs.items():
            event_map[str(match_id)] = event_id
        unpaired += len(fixtures) - len(pairs)
    write_json(event_map_path(competition_key), event_map)
    return unpaired


def summary_tasks(competition_key: str, league: str, match_ids: Iterable[int], event_map: Dict[str, str]) -> List[Tuple[Callable, ...]]:
    """Download tasks for the paired matches whose summary is not on disk yet."""
    return [
        (fetch_summary, competition_key, league, match_id, event_map[str(match_id)]) for match_id in match_ids
        if str(match_id) in event_map and not match_payload_path(competition_key, ESPN_PROVIDER, match_id, "summary").exists()
    ]


# ---------------------------------------------------------------- totals and odds


def num(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def team_stat_pair(espn: Optional[Dict[str, Any]], key: str) -> Optional[Tuple[float, float]]:
    """(home, away) of one ESPN team statistic, or None when either side lacks it."""
    sides = {t.get("homeAway"): t.get("statistics") or {} for t in (espn or {}).get("teams") or []}
    if "home" not in sides or "away" not in sides:
        return None
    home, away = num(sides["home"].get(key)), num(sides["away"].get(key))
    return (home, away) if home is not None and away is not None else None


def american_to_decimal(value: Any) -> Optional[float]:
    text = str(value or "").strip().replace("+", "")
    if not text or text.upper() in {"EVEN", "EV"}:
        return 2.0 if text else None
    try:
        number = float(text)
    except ValueError:
        return None
    if number == 0:
        return None
    return round(1 + (number / 100 if number > 0 else 100 / abs(number)), 4)


def odds_row(espn: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """``external_match_odds`` columns from the summary's DraftKings moneyline and 2.5 total (opening and closing)."""
    odds = (espn or {}).get("odds") or {}
    moneyline = odds.get("moneyline") or {}
    if not moneyline:
        return None

    def price(side: str, when: str) -> Optional[float]:
        return american_to_decimal(((moneyline.get(side) or {}).get(when) or {}).get("odds"))

    total = odds.get("total") or {}
    over25 = {}
    if str(((total.get("over") or {}).get("close") or {}).get("line", "")).lstrip("ou") == "2.5":
        over25 = {
            "over_25_open": american_to_decimal(((total.get("over") or {}).get("open") or {}).get("odds")),
            "under_25_open": american_to_decimal(((total.get("under") or {}).get("open") or {}).get("odds")),
            "over_25_last_seen": american_to_decimal(((total.get("over") or {}).get("close") or {}).get("odds")),
            "under_25_last_seen": american_to_decimal(((total.get("under") or {}).get("close") or {}).get("odds")),
        }
    row = {
        "bookmaker": odds.get("provider") or "ESPN",
        "home_open": price("home", "open"), "draw_open": price("draw", "open"), "away_open": price("away", "open"),
        "home_last_seen": price("home", "close"), "draw_last_seen": price("draw", "close"), "away_last_seen": price("away", "close"),
        **over25,
        "raw_markets_json": json.dumps({"moneyline": moneyline, "total": total}, ensure_ascii=False),
    }
    return row if row["home_last_seen"] and row["away_last_seen"] else None


def store_odds(conn, match_id: int, season: str, event_id: Optional[str], espn: Optional[Dict[str, Any]], fetched_at: str) -> bool:
    row = odds_row(espn) if espn else None
    if not row:
        return False
    columns = ["match_id", "provider", "provider_match_id", "provider_season_id", *row.keys(), "fetched_at_utc"]
    conn.execute(
        f"INSERT OR REPLACE INTO external_match_odds ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
        (match_id, ESPN_PROVIDER, event_id or "", season, *row.values(), fetched_at),
    )
    return True
