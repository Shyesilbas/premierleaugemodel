"""Bring Bundesliga seasons up to date: fixtures from DFL, then per-match statistics from DFL and ESPN.

Usage: python3 -m src.ingest.sync_bundesliga_match_data --seasons 2019_20 2020_21 ... [--workers 4] [--rederive]

What it does, per season:
1. refreshes the fixture list and results from the DFL feed (``sync_competition_data``);
2. for every finished match, downloads what is not on disk yet, ``--workers`` requests at a time:
   DFL ``stats`` and ``lineup`` and the ESPN match ``summary`` (trimmed to the fields the app reads). ESPN events are
   paired with DFL matches by kick-off time and final score, club names only break ties; the pairing is cached in
   ``raw/espn/event_map.json``;
3. reads the DFL matchday feed for the referee and stadium of every match (finished matchdays once, cached under
   ``raw/dfl/matchdays/``; open ones while their next kick-off is at most 10 days away);
4. stores the payloads in ``external_match_payloads`` (providers ``DFL`` and ``ESPN``) plus the derived ``BUNDESLIGA``
   ``player_stats`` and ``team_stats`` (``src/ingest/bundesliga_payloads.py``), fills the ``matches`` totals
   (corners, shots, shots on target, saves, fouls, cards, xG from 2021/22, venue) and the ESPN DraftKings 1X2 / O/U 2.5
   opening and closing odds in ``external_match_odds``.

Files already on disk are never fetched again, so an interrupted run resumes where it stopped.

Reads:  ``wapp.bapi.bundesliga.com`` (DFL) and ``site.api.espn.com`` (ESPN); public, no key.
Writes: ``data/competitions/bundesliga/raw/{dfl,espn}/...`` and ``data/football.db``.
Needs:  nothing. Takes the competition lock and exits with code 3 when another sync of the Bundesliga is running.
"""

from __future__ import annotations

import argparse
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

import requests

from src.competitions.registry import get_competition
from src.config import configure_logging
from src.ingest.club_names import club_similarity
from src.ingest.providers.bundesliga import (
    DFL_PROVIDER,
    ESPN_PROVIDER,
    dfl_match_url,
    dfl_matchday_url,
    espn_scoreboard_url,
    espn_summary_url,
    get_json,
    is_finished,
    kickoff_utc,
    local_match_id,
    referee_name,
)
from src.ingest.bundesliga_payloads import DERIVED_PROVIDER, build_player_stats_payload, build_team_stats_payload
from src.ingest.raw_store import CompetitionSyncRunning, competition_lock, match_payload_path, provider_dir, season_file_path, write_json

logger = logging.getLogger("sync_bundesliga_match_data")
COMPETITION_KEY = "bundesliga"
LOCK_EXIT_CODE = 3
DEFAULT_WORKERS = 4
PAIRING_WINDOW = timedelta(hours=3)
NAME_ONLY_MIN_SIMILARITY = 0.9  # both clubs, for pairing a match whose score differs between the feeds
DFL_KINDS = ("stats", "lineup")
COMPLETE_KINDS = {f"{DFL_PROVIDER}:stats", f"{DFL_PROVIDER}:lineup", f"{ESPN_PROVIDER}:summary",
                  f"{DERIVED_PROVIDER}:player_stats", f"{DERIVED_PROVIDER}:team_stats"}
MATCHDAY_LOOKAHEAD = timedelta(days=10)  # referees are named a few days before a matchday
_local = threading.local()


def _session() -> requests.Session:
    if not hasattr(_local, "session"):
        _local.session = requests.Session()
    return _local.session


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read(path) -> Optional[Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


# ---------------------------------------------------------------- ESPN trimming and pairing


def trim_espn_summary(summary: Dict[str, Any]) -> Dict[str, Any]:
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
        "odds": {
            "provider": (pick.get("provider") or {}).get("name"),
            "moneyline": pick.get("moneyline"),
            "total": pick.get("total"),
            "overUnder": pick.get("overUnder"),
        } if pick else None,
    }


def _scoreboard_path(day: str):
    return provider_dir(COMPETITION_KEY, ESPN_PROVIDER) / "scoreboard" / f"{day}.json"


def scoreboard_events(day: str) -> List[Dict[str, Any]]:
    """ESPN events of one day, cached once every event of that day has finished."""
    path = _scoreboard_path(day)
    cached = _read(path)
    if cached is not None:
        return cached
    data = get_json(espn_scoreboard_url(day), _session()) or {}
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


def pair_events(fixtures: List[Dict[str, Any]], events: List[Dict[str, Any]]) -> Dict[int, str]:
    """local match id -> ESPN event id for one day: kick-off within three hours and the same final score; when several
    matches remain, the best club-name similarity wins. A second pass pairs what is left by club names alone when both
    names match closely: a result changed at the table (Union Berlin - Bochum 2024/25, played 1-1, awarded 0-2) keeps
    the score played in the DFL feed but the awarded one at ESPN."""
    candidates: List[Tuple[bool, float, float, int, str]] = []
    for event in events:
        when = _event_time(event)
        for fixture in fixtures:
            ko = kickoff_utc(fixture)
            if when is None or ko is None or abs(ko - when) > PAIRING_WINDOW:
                continue
            score = fixture.get("score") or {}
            same_score = (_score(event["home_score"]), _score(event["away_score"])) == (
                (score.get("home") or {}).get("fulltime"), (score.get("away") or {}).get("fulltime"))
            teams = fixture.get("teams") or {}
            home = club_similarity(event["home"] or "", (teams.get("home") or {}).get("nameFull") or "")
            away = club_similarity(event["away"] or "", (teams.get("away") or {}).get("nameFull") or "")
            candidates.append((same_score, home, away, local_match_id(fixture["matchId"]), event["id"]))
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


# ---------------------------------------------------------------- match totals and odds


def _num(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _pair(home: Optional[float], away: Optional[float]) -> Optional[Tuple[float, float]]:
    return (home, away) if home is not None and away is not None else None


def match_totals(dfl_stats: Optional[Dict[str, Any]], espn: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """``matches`` columns from the two feeds; DFL first for what it measures (corners, xG), ESPN for cards and saves."""
    totals: Dict[str, Any] = {}
    dfl = dfl_stats or {}

    def dfl_pair(key: str) -> Optional[Tuple[float, float]]:
        item = dfl.get(key) or {}
        return _pair(_num(item.get("homeValue")), _num(item.get("awayValue")))

    espn_sides = {t.get("homeAway"): t.get("statistics") or {} for t in (espn or {}).get("teams") or []}

    def espn_pair(key: str) -> Optional[Tuple[float, float]]:
        if "home" not in espn_sides or "away" not in espn_sides:
            return None
        return _pair(_num(espn_sides["home"].get(key)), _num(espn_sides["away"].get(key)))

    corners = dfl_pair("cornerKicks") or espn_pair("wonCorners")
    if corners:
        totals.update(home_won_corners=corners[0], away_won_corners=corners[1], total_corners=sum(corners))
    shots = espn_pair("totalShots")
    if shots is None:
        on, off = dfl_pair("shotsOnTarget"), dfl_pair("shotsOffTarget")
        shots = (on[0] + off[0], on[1] + off[1]) if on and off else None
    if shots:
        totals["total_shots"] = sum(shots)
    on_target = espn_pair("shotsOnTarget") or dfl_pair("shotsOnTarget")
    if on_target:
        totals["total_shots_ontarget"] = sum(on_target)
    saves = espn_pair("saves")
    if saves:
        totals["total_saves"] = sum(saves)
    fouls = espn_pair("foulsCommitted") or dfl_pair("fouls")
    if fouls:
        totals["total_fouls"] = sum(fouls)
    yellow, red = espn_pair("yellowCards"), espn_pair("redCards")
    if yellow and red:
        totals.update(home_total_yel_card=yellow[0], away_total_yel_card=yellow[1], home_total_red_card=red[0],
                      away_total_red_card=red[1], total_yellow_cards=sum(yellow), total_red_cards=sum(red),
                      total_cards=sum(yellow) + sum(red))
    xg = dfl_pair("xGoals") or dfl_pair("XGoals")
    if xg and (xg[0] > 0 or xg[1] > 0):  # the DFL feed reports 0/0 before xG existed (2021/22)
        totals.update(home_xg=round(xg[0], 4), away_xg=round(xg[1], 4), total_xg=round(xg[0] + xg[1], 4))
    if espn and espn.get("venue"):
        totals["ground_name"] = espn["venue"]
    return totals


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


# ---------------------------------------------------------------- downloads


def _fetch_dfl(fixture: Dict[str, Any], kind: str) -> Tuple[int, str, bool]:
    match_id = local_match_id(fixture["matchId"])
    payload = get_json(dfl_match_url(fixture, kind), _session())
    usable = isinstance(payload, dict) and (("cornerKicks" in payload) if kind == "stats" else bool(payload.get("home")))
    if usable:
        write_json(match_payload_path(COMPETITION_KEY, DFL_PROVIDER, match_id, kind), payload)
    return match_id, kind, usable


def _fetch_espn(match_id: int, event_id: str) -> Tuple[int, str, bool]:
    payload = get_json(espn_summary_url(event_id), _session())
    usable = isinstance(payload, dict) and bool((payload.get("boxscore") or {}).get("teams"))
    if usable:
        write_json(match_payload_path(COMPETITION_KEY, ESPN_PROVIDER, match_id, "summary"), trim_espn_summary(payload))
    return match_id, "summary", usable


def _run_parallel(tasks: List[Tuple[Any, ...]], workers: int) -> Tuple[int, int]:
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


def _event_map_path():
    return provider_dir(COMPETITION_KEY, ESPN_PROVIDER) / "event_map.json"


def pair_with_espn(finished: List[Dict[str, Any]], event_map: Dict[str, str], workers: int) -> int:
    """Fill ``event_map`` (local id -> ESPN event id) for finished matches not paired yet; returns how many stay unpaired."""
    todo = [f for f in finished if str(local_match_id(f["matchId"])) not in event_map]
    by_day: Dict[str, List[Dict[str, Any]]] = {}
    for fixture in todo:
        ko = kickoff_utc(fixture)
        if ko is not None:
            by_day.setdefault(ko.strftime("%Y%m%d"), []).append(fixture)
    if not by_day:
        return 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        days = dict(zip(by_day, pool.map(_safe_scoreboard, list(by_day))))
    unpaired = 0
    for day, fixtures in by_day.items():
        pairs = pair_events(fixtures, days.get(day) or [])
        for match_id, event_id in pairs.items():
            event_map[str(match_id)] = event_id
        unpaired += len(fixtures) - len(pairs)
    write_json(_event_map_path(), event_map)
    return unpaired


def _safe_scoreboard(day: str) -> List[Dict[str, Any]]:
    try:
        return scoreboard_events(day)
    except Exception as exc:
        logger.warning("ESPN scoreboard %s unavailable: %s", day, exc)
        return []


# ---------------------------------------------------------------- database


def store_match(conn, match_id: int, season: str, event_id: Optional[str]) -> bool:
    """Copy the files of one match into SQLite; True when it had any payload."""
    from src.db.database import encode_payload

    stats = _read(match_payload_path(COMPETITION_KEY, DFL_PROVIDER, match_id, "stats"))
    lineup = _read(match_payload_path(COMPETITION_KEY, DFL_PROVIDER, match_id, "lineup"))
    espn = _read(match_payload_path(COMPETITION_KEY, ESPN_PROVIDER, match_id, "summary"))
    now = _now()
    stored = False
    match = conn.execute("SELECT home_id, away_id FROM matches WHERE match_id = ?", (match_id,)).fetchone()
    derived = (
        (DERIVED_PROVIDER, "player_stats", build_player_stats_payload({"home_id": match[0], "away_id": match[1]}, espn, lineup), str(match_id)),
        (DERIVED_PROVIDER, "team_stats", build_team_stats_payload(stats, espn), str(match_id)),
    ) if match else ()
    for provider, kind, payload, ref in ((DFL_PROVIDER, "stats", stats, str(match_id)), (DFL_PROVIDER, "lineup", lineup, str(match_id)),
                                         (ESPN_PROVIDER, "summary", espn, event_id or ""), *derived):
        if payload is None:
            continue
        conn.execute(
            "INSERT OR REPLACE INTO external_match_payloads (match_id, provider, kind, provider_match_id, payload, fetched_at_utc) VALUES (?,?,?,?,?,?)",
            (match_id, provider, kind, ref, encode_payload(payload), now),
        )
        stored = True
    totals = match_totals(stats, espn)
    venue = totals.pop("ground_name", None)
    if venue:  # ESPN's venue only fills a blank: the DFL matchday feed names the stadium as it was called that season
        conn.execute("UPDATE matches SET ground_name = ? WHERE match_id = ? AND COALESCE(ground_name, '') = ''", (venue, match_id))
    if totals:
        conn.execute(f"UPDATE matches SET {', '.join(f'{c} = ?' for c in totals)} WHERE match_id = ?", (*totals.values(), match_id))
    row = odds_row(espn) if espn else None
    if row:
        columns = ["match_id", "provider", "provider_match_id", "provider_season_id", *row.keys(), "fetched_at_utc"]
        conn.execute(
            f"INSERT OR REPLACE INTO external_match_odds ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
            (match_id, ESPN_PROVIDER, event_id or "", season, *row.values(), now),
        )
    return stored


def _matchday_path(matchday_id: str):
    return provider_dir(COMPETITION_KEY, DFL_PROVIDER) / "matchdays" / f"{matchday_id}.json"


def _fetch_matchday(season_id: str, matchday_id: str, final: bool) -> Tuple[str, Optional[Dict[str, Any]]]:
    payload = get_json(dfl_matchday_url(season_id, matchday_id), _session())
    if payload and final:  # a finished matchday never changes again
        write_json(_matchday_path(matchday_id), payload)
    return matchday_id, payload


def sync_officials(fixtures: List[Dict[str, Any]], conn, workers: int) -> Dict[str, int]:
    """Referee and stadium of every match from the DFL matchday feed.

    A matchday whose matches are all finished is downloaded once and kept on disk; an open one is read again on every
    run while its next kick-off is within ``MATCHDAY_LOOKAHEAD`` (when the referees are announced)."""
    now = datetime.now(timezone.utc)
    by_day: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for f in fixtures:
        if f.get("dflDatalibraryMatchdayId") and f.get("dflDatalibrarySeasonId"):
            by_day.setdefault((f["dflDatalibrarySeasonId"], f["dflDatalibraryMatchdayId"]), []).append(f)
    entries: Dict[str, Dict[str, Any]] = {}
    tasks = []
    for (season_id, matchday_id), day in by_day.items():
        final = all(is_finished(f) for f in day)
        cached = _read(_matchday_path(matchday_id)) if final else None
        if cached is not None:
            entries.update(cached)
            continue
        kickoffs = [k for k in (kickoff_utc(f) for f in day if not is_finished(f)) if k is not None]
        if not final and (not kickoffs or min(kickoffs) - now > MATCHDAY_LOOKAHEAD):
            continue
        tasks.append((season_id, matchday_id, final))
    fetched = 0
    if tasks:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for future in as_completed([pool.submit(_fetch_matchday, *t) for t in tasks]):
                try:
                    _, payload = future.result()
                except requests.RequestException as exc:
                    logger.warning("DFL matchday feed failed: %s", exc)
                    continue
                if payload:
                    entries.update(payload)
                    fetched += 1
    updated = 0
    for dfl_id, entry in entries.items():
        if not isinstance(entry, dict):
            continue
        ref, stadium = referee_name(entry), (entry.get("stadiumName") or "").strip()
        if not ref and not stadium:
            continue
        cur = conn.execute(
            "UPDATE matches SET referee_name = COALESCE(?, referee_name), ground_name = COALESCE(NULLIF(?, ''), ground_name) "
            "WHERE match_id = ? AND (COALESCE(referee_name, '') != COALESCE(?, referee_name, '') OR COALESCE(ground_name, '') != COALESCE(NULLIF(?, ''), ground_name, ''))",
            (ref, stadium, local_match_id(dfl_id), ref, stadium),
        )
        updated += cur.rowcount
    return {"matchdays_downloaded": fetched, "officials_updated": updated}


def _stored_kinds(conn, competition_id: int, season: str) -> Dict[int, set]:
    rows = conn.execute(
        "SELECT p.match_id, p.provider || ':' || p.kind FROM external_match_payloads p JOIN matches m ON m.match_id = p.match_id "
        "WHERE m.competition_id = ? AND m.season = ? AND p.provider IN (?, ?, ?)",
        (competition_id, season, DFL_PROVIDER, ESPN_PROVIDER, DERIVED_PROVIDER),
    ).fetchall()
    out: Dict[int, set] = {}
    for match_id, kind in rows:
        out.setdefault(int(match_id), set()).add(kind)
    return out


# ---------------------------------------------------------------- orchestration


def sync_season(season: str, workers: int = DEFAULT_WORKERS, conn=None, rederive: bool = False) -> Dict[str, Any]:
    from src.db.database import ensure_external_payload_tables, get_db, init_db
    from src.ingest.sync_competition_data import sync_competition_season

    comp = get_competition(COMPETITION_KEY)
    init_db()
    own = conn is None
    conn = conn or get_db()
    try:
        ensure_external_payload_tables(conn)
        rows = sync_competition_season(COMPETITION_KEY, season, conn)
        fixtures = _read(season_file_path(COMPETITION_KEY, DFL_PROVIDER, "fixtures", season)) or []
        finished = [f for f in fixtures if is_finished(f)]

        dfl_tasks = [
            (_fetch_dfl, f, kind) for f in finished for kind in DFL_KINDS
            if not match_payload_path(COMPETITION_KEY, DFL_PROVIDER, local_match_id(f["matchId"]), kind).exists()
        ]
        dfl_done, dfl_failed = _run_parallel(dfl_tasks, workers)

        event_map: Dict[str, str] = _read(_event_map_path()) or {}
        unpaired = pair_with_espn(finished, event_map, workers)
        espn_tasks = [
            (_fetch_espn, local_match_id(f["matchId"]), event_map[str(local_match_id(f["matchId"]))]) for f in finished
            if str(local_match_id(f["matchId"])) in event_map
            and not match_payload_path(COMPETITION_KEY, ESPN_PROVIDER, local_match_id(f["matchId"]), "summary").exists()
        ]
        espn_done, espn_failed = _run_parallel(espn_tasks, workers)

        have = _stored_kinds(conn, comp.id, season)
        fresh = {t[1]["matchId"] for t in dfl_tasks} | {t[1] for t in espn_tasks}
        stored = 0
        for fixture in finished:
            match_id = local_match_id(fixture["matchId"])
            complete = COMPLETE_KINDS <= have.get(match_id, set())
            if complete and not rederive and fixture["matchId"] not in fresh and match_id not in fresh:
                continue
            stored += int(store_match(conn, match_id, season, event_map.get(str(match_id))))
        officials = sync_officials(fixtures, conn, workers)
        conn.commit()
    finally:
        if own:
            conn.close()
    summary = {
        "season": season, "fixtures": rows, "finished": len(finished), "dfl_downloaded": dfl_done, "dfl_missing": dfl_failed,
        "espn_downloaded": espn_done, "espn_missing": espn_failed, "espn_unpaired": unpaired, "matches_stored": stored,
        **officials,
    }
    logger.info("bundesliga %s: %s", season, summary)
    return summary


def sync_seasons(seasons: Iterable[str], workers: int = DEFAULT_WORKERS, rederive: bool = False) -> List[Dict[str, Any]]:
    return [sync_season(season, workers, rederive=rederive) for season in seasons]


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seasons", nargs="+", default=["2026_27"], help="season labels such as 2019_20 (default 2026_27)")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS, help="parallel requests (default 4)")
    parser.add_argument("--rederive", action="store_true",
                        help="rebuild the derived BUNDESLIGA player_stats/team_stats payloads of every finished match from the files on disk")
    args = parser.parse_args()
    try:
        with competition_lock(COMPETITION_KEY):
            results = sync_seasons(args.seasons, max(1, args.workers), args.rederive)
    except CompetitionSyncRunning:
        raise SystemExit(LOCK_EXIT_CODE)
    print("BUNDESLIGA_SYNC " + json.dumps(results, ensure_ascii=False))


if __name__ == "__main__":
    main()
