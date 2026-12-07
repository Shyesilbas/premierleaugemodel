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
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

import requests

from src.competitions.registry import get_competition
from src.config import configure_logging
from src.ingest.bundesliga_payloads import DERIVED_PROVIDER, build_player_stats_payload, build_team_stats_payload
from src.ingest.espn_soccer import (
    ESPN_PROVIDER,
    PairingFixture,
    american_to_decimal,  # noqa: F401  (re-exported for the tests)
    load_event_map,
    num as _num,
    odds_row,  # noqa: F401
    pair_finished,
    read_json as _read,
    run_parallel,
    session as _session,
    store_odds,
    summary_tasks,
    team_stat_pair,
)
from src.ingest.espn_soccer import pair_events as _pair_espn
from src.ingest.providers.bundesliga import (
    DFL_PROVIDER,
    ESPN_LEAGUE,
    dfl_match_url,
    dfl_matchday_url,
    get_json,
    is_finished,
    kickoff_utc,
    local_match_id,
    referee_name,
)
from src.ingest.raw_store import CompetitionSyncRunning, competition_lock, match_payload_path, provider_dir, season_file_path, write_json

logger = logging.getLogger("sync_bundesliga_match_data")
COMPETITION_KEY = "bundesliga"
LOCK_EXIT_CODE = 3
DEFAULT_WORKERS = 4
DFL_KINDS = ("stats", "lineup")
COMPLETE_KINDS = {f"{DFL_PROVIDER}:stats", f"{DFL_PROVIDER}:lineup", f"{ESPN_PROVIDER}:summary",
                  f"{DERIVED_PROVIDER}:player_stats", f"{DERIVED_PROVIDER}:team_stats"}
MATCHDAY_LOOKAHEAD = timedelta(days=10)  # referees are named a few days before a matchday


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def pairing_fixture(fixture: Dict[str, Any]) -> PairingFixture:
    score = fixture.get("score") or {}
    teams = fixture.get("teams") or {}
    return PairingFixture(
        match_id=local_match_id(fixture["matchId"]), kickoff=kickoff_utc(fixture),
        home=(teams.get("home") or {}).get("nameFull") or "", away=(teams.get("away") or {}).get("nameFull") or "",
        home_score=(score.get("home") or {}).get("fulltime"), away_score=(score.get("away") or {}).get("fulltime"),
    )


def pair_events(fixtures: List[Dict[str, Any]], events: List[Dict[str, Any]]) -> Dict[int, str]:
    """DFL fixtures paired with one day of ESPN events (``espn_soccer.pair_events``)."""
    return _pair_espn([pairing_fixture(f) for f in fixtures], events)


def _pair(home: Optional[float], away: Optional[float]) -> Optional[Tuple[float, float]]:
    return (home, away) if home is not None and away is not None else None


def match_totals(dfl_stats: Optional[Dict[str, Any]], espn: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """``matches`` columns from the two feeds; DFL first for what it measures (corners, xG), ESPN for cards and saves."""
    totals: Dict[str, Any] = {}
    dfl = dfl_stats or {}

    def dfl_pair(key: str) -> Optional[Tuple[float, float]]:
        item = dfl.get(key) or {}
        return _pair(_num(item.get("homeValue")), _num(item.get("awayValue")))

    def espn_pair(key: str) -> Optional[Tuple[float, float]]:
        return team_stat_pair(espn, key)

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


# ---------------------------------------------------------------- downloads


def _fetch_dfl(fixture: Dict[str, Any], kind: str) -> Tuple[int, str, bool]:
    match_id = local_match_id(fixture["matchId"])
    payload = get_json(dfl_match_url(fixture, kind), _session())
    usable = isinstance(payload, dict) and (("cornerKicks" in payload) if kind == "stats" else bool(payload.get("home")))
    if usable:
        write_json(match_payload_path(COMPETITION_KEY, DFL_PROVIDER, match_id, kind), payload)
    return match_id, kind, usable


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
    store_odds(conn, match_id, season, event_id, espn, now)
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
        dfl_done, dfl_failed = run_parallel(dfl_tasks, workers)

        event_map = load_event_map(COMPETITION_KEY)
        unpaired = pair_finished(COMPETITION_KEY, ESPN_LEAGUE, [pairing_fixture(f) for f in finished], event_map, workers)
        espn_tasks = summary_tasks(COMPETITION_KEY, ESPN_LEAGUE, [local_match_id(f["matchId"]) for f in finished], event_map)
        espn_done, espn_failed = run_parallel(espn_tasks, workers)

        have = _stored_kinds(conn, comp.id, season)
        fresh = {t[1]["matchId"] for t in dfl_tasks} | {t[3] for t in espn_tasks}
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
