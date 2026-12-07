"""Bring La Liga seasons up to date: fixtures from LaLiga's gameweek pages, then per-match data from LaLiga and ESPN.

Usage: python3 -m src.ingest.sync_laliga_match_data --seasons 2019_20 2020_21 ... [--workers 4] [--rederive]

What it does, per season:
1. refreshes the fixture list, results, stadiums and referees from the 38 gameweek pages (``sync_competition_data`` with
   ``LaLigaProvider``; a finished gameweek is read once and kept, an open one while its next kick-off is close);
2. for every finished match, downloads what is not on disk yet, ``--workers`` requests at a time: the LaLiga match page
   (Opta team statistics incl. throw-ins, formations, lineups with photos, head coach; from 2023/24) and the ESPN match
   summary (per-player basics, events, venue, attendance, odds), ESPN events paired by kick-off and score
   (``espn_soccer``, cached in ``raw/espn/event_map.json``);
3. stores the payloads in ``external_match_payloads`` (provider ``LALIGA`` kind ``match``, ``ESPN`` kind ``summary``) and
   the derived ``LALIGA`` ``player_stats`` / ``team_stats`` (``derived_payloads``), fills the ``matches`` totals
   (corners, throw-ins, shots, shots on target, saves, fouls, cards) and the DraftKings odds (``external_match_odds``).

Files already on disk are never fetched again, so closed seasons cost nothing after the first run. A match page that
answers 404 is remembered in ``raw/laliga/match_pages_missing.json`` and not asked again.

Reads:  www.laliga.com (public pages, no key) and site.api.espn.com (``esp.1``, no key).
Writes: ``data/competitions/la_liga/raw/{laliga,espn}/...`` and ``data/football.db``.
Needs:  nothing. Takes the competition lock and exits with code 3 when another La Liga sync is running.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src.competitions.registry import get_competition
from src.config import configure_logging
from src.ingest.derived_payloads import laliga_people, player_stats_from_espn, team_stats_payload
from src.ingest.espn_soccer import (
    ESPN_PROVIDER,
    PairingFixture,
    load_event_map,
    pair_finished,
    read_json,
    run_parallel,
    session,
    store_odds,
    summary_tasks,
    team_stat_pair,
)
from src.ingest.providers.laliga import (
    has_kickoff_time,
    COMPETITION_KEY,
    ESPN_LEAGUE,
    LALIGA_PROVIDER,
    has_match_pages,
    is_finished,
    kickoff_utc,
    local_match_id,
    match_url,
    next_data,
    trim_match_page,
)
from src.ingest.public_feeds import get_text
from src.ingest.raw_store import CompetitionSyncRunning, competition_lock, match_payload_path, provider_dir, season_file_path, write_json

logger = logging.getLogger("sync_laliga_match_data")
LOCK_EXIT_CODE = 3
DEFAULT_WORKERS = 4
DERIVED_KINDS = ("player_stats", "team_stats")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def pairing_fixture(fixture: Dict[str, Any]) -> PairingFixture:
    home, away = fixture.get("home_team") or {}, fixture.get("away_team") or {}
    return PairingFixture(
        match_id=local_match_id(fixture["id"]), kickoff=kickoff_utc(fixture),
        home=home.get("nickname") or home.get("name") or "", away=away.get("nickname") or away.get("name") or "",
        home_score=fixture.get("home_score"), away_score=fixture.get("away_score"), timed=has_kickoff_time(fixture),
    )


# ---------------------------------------------------------------- match pages


def _missing_path():
    return provider_dir(COMPETITION_KEY, LALIGA_PROVIDER) / "match_pages_missing.json"


def _fetch_match_page(fixture: Dict[str, Any]) -> Tuple[int, str, bool]:
    match_id = local_match_id(fixture["id"])
    page = trim_match_page(next_data(get_text(match_url(fixture["slug"]), session())) or {})
    if page:
        write_json(match_payload_path(COMPETITION_KEY, LALIGA_PROVIDER, match_id, "match"), page)
    return match_id, "match", page is not None


def fetch_match_pages(season: str, finished: List[Dict[str, Any]], workers: int) -> Tuple[int, int]:
    if not has_match_pages(season):
        return 0, 0
    missing = set(read_json(_missing_path()) or [])
    todo = [f for f in finished if f.get("slug") and f["id"] not in missing
            and not match_payload_path(COMPETITION_KEY, LALIGA_PROVIDER, local_match_id(f["id"]), "match").exists()]
    done, failed = run_parallel([(_fetch_match_page, f) for f in todo], workers)
    if failed:
        still = {f["id"] for f in todo if not match_payload_path(COMPETITION_KEY, LALIGA_PROVIDER, local_match_id(f["id"]), "match").exists()}
        write_json(_missing_path(), sorted(missing | still))
    return done, failed


# ---------------------------------------------------------------- totals


def _side(stats: Dict[str, Any], side: str, key: str) -> Optional[float]:
    value = (stats.get(side) or {}).get(key)
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def match_totals(page: Optional[Dict[str, Any]], espn: Optional[Dict[str, Any]], missing_is_zero: bool = True) -> Dict[str, Any]:
    """``matches`` columns: Opta-keyed team totals first (``page["stats"]``: the LaLiga match page from 2023/24, or the
    Lega Serie A statistics under Opta keys), ESPN otherwise.

    Opta leaves a zero count out of a side (no red card -> no ``total_red_card``), so a missing key on a page that has
    statistics counts as 0; with ``missing_is_zero=False`` (Lega drops what it did not record) a missing key falls back
    to ESPN. ESPN values are used only where the page has none."""
    stats = (page or {}).get("stats") or {}
    has_opta = bool(stats.get("home") and stats.get("away"))

    def opta(key: str) -> Optional[Tuple[float, float]]:
        if not has_opta:
            return None
        home, away = _side(stats, "home", key), _side(stats, "away", key)
        if not missing_is_zero and (home is None or away is None):
            return None
        return (home or 0.0, away or 0.0)

    totals: Dict[str, Any] = {}
    corners = opta("won_corners") or team_stat_pair(espn, "wonCorners")
    if corners:
        totals.update(home_won_corners=corners[0], away_won_corners=corners[1], total_corners=sum(corners))
    throws = opta("total_throws")
    if throws:
        totals.update(home_total_throws=throws[0], away_total_throws=throws[1], total_throws=sum(throws))
    shots = opta("total_scoring_att") or team_stat_pair(espn, "totalShots")
    if shots:
        totals["total_shots"] = sum(shots)
    on_target = opta("ontarget_scoring_att") or team_stat_pair(espn, "shotsOnTarget")
    if on_target:
        totals["total_shots_ontarget"] = sum(on_target)
    saves = opta("saves") or team_stat_pair(espn, "saves")
    if saves:
        totals["total_saves"] = sum(saves)
    fouls = opta("fk_foul_lost") or team_stat_pair(espn, "foulsCommitted")
    if fouls:
        totals["total_fouls"] = sum(fouls)
    yellow = opta("total_yel_card") or team_stat_pair(espn, "yellowCards")
    red = opta("total_red_card") or team_stat_pair(espn, "redCards")
    if yellow and red:
        totals.update(home_total_yel_card=yellow[0], away_total_yel_card=yellow[1], home_total_red_card=red[0],
                      away_total_red_card=red[1], total_yellow_cards=sum(yellow), total_red_cards=sum(red),
                      total_cards=sum(yellow) + sum(red))
    return totals


# ---------------------------------------------------------------- database


def store_match(conn, match_id: int, season: str, event_id: Optional[str]) -> bool:
    """Copy the files of one match into SQLite, with the derived player and team payloads; True when it had any payload."""
    from src.db.database import encode_payload

    page = read_json(match_payload_path(COMPETITION_KEY, LALIGA_PROVIDER, match_id, "match"))
    espn = read_json(match_payload_path(COMPETITION_KEY, ESPN_PROVIDER, match_id, "summary"))
    row = conn.execute("SELECT home_id, away_id FROM matches WHERE match_id = ?", (match_id,)).fetchone()
    now = _now()
    payloads = [(LALIGA_PROVIDER, "match", page, str(match_id)), (ESPN_PROVIDER, "summary", espn, event_id or "")]
    if row:
        match = {"home_id": row[0], "away_id": row[1]}
        payloads += [
            (LALIGA_PROVIDER, "player_stats", player_stats_from_espn(match, espn, laliga_people(page)), str(match_id)),
            (LALIGA_PROVIDER, "team_stats", team_stats_payload(page, espn), str(match_id)),
        ]
    stored = False
    for provider, kind, payload, ref in payloads:
        if payload is None:
            continue
        conn.execute(
            "INSERT OR REPLACE INTO external_match_payloads (match_id, provider, kind, provider_match_id, payload, fetched_at_utc) VALUES (?,?,?,?,?,?)",
            (match_id, provider, kind, ref, encode_payload(payload), now),
        )
        stored = True
    totals = match_totals(page, espn)
    if totals:
        conn.execute(f"UPDATE matches SET {', '.join(f'{c} = ?' for c in totals)} WHERE match_id = ?", (*totals.values(), match_id))
    if espn and espn.get("venue"):  # ESPN's venue only fills a blank: LaLiga names the stadium
        conn.execute("UPDATE matches SET ground_name = ? WHERE match_id = ? AND COALESCE(ground_name, '') = ''", (espn["venue"], match_id))
    if espn and espn.get("referee"):  # likewise the referee, for the few matches LaLiga lists without officials
        conn.execute("UPDATE matches SET referee_name = ? WHERE match_id = ? AND COALESCE(referee_name, '') = ''", (espn["referee"], match_id))
    store_odds(conn, match_id, season, event_id, espn, now)
    return stored


def _stored_kinds(conn, competition_id: int, season: str) -> Dict[int, set]:
    rows = conn.execute(
        "SELECT p.match_id, p.provider || ':' || p.kind FROM external_match_payloads p JOIN matches m ON m.match_id = p.match_id "
        "WHERE m.competition_id = ? AND m.season = ? AND p.provider IN (?, ?)",
        (competition_id, season, LALIGA_PROVIDER, ESPN_PROVIDER),
    ).fetchall()
    out: Dict[int, set] = {}
    for match_id, kind in rows:
        out.setdefault(int(match_id), set()).add(kind)
    return out


def _complete_kinds(season: str) -> set:
    kinds = {f"{ESPN_PROVIDER}:summary", *(f"{LALIGA_PROVIDER}:{k}" for k in DERIVED_KINDS)}
    return kinds | ({f"{LALIGA_PROVIDER}:match"} if has_match_pages(season) else set())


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
        fixtures = read_json(season_file_path(COMPETITION_KEY, LALIGA_PROVIDER.lower(), "fixtures", season)) or []
        finished = [f for f in fixtures if is_finished(f)]

        pages_done, pages_failed = fetch_match_pages(season, finished, workers)
        event_map = load_event_map(COMPETITION_KEY)
        unpaired = pair_finished(COMPETITION_KEY, ESPN_LEAGUE, [pairing_fixture(f) for f in finished], event_map, workers)
        espn_tasks = summary_tasks(COMPETITION_KEY, ESPN_LEAGUE, [local_match_id(f["id"]) for f in finished], event_map)
        espn_done, espn_failed = run_parallel(espn_tasks, workers)

        have = _stored_kinds(conn, comp.id, season)
        wanted = _complete_kinds(season)
        missing_pages = set(read_json(_missing_path()) or [])
        stored = 0
        for fixture in finished:
            match_id = local_match_id(fixture["id"])
            need = wanted - ({f"{LALIGA_PROVIDER}:match"} if fixture["id"] in missing_pages else set())
            if not rederive and need <= have.get(match_id, set()):
                continue
            stored += int(store_match(conn, match_id, season, event_map.get(str(match_id))))
        conn.commit()
    finally:
        if own:
            conn.close()
    summary = {
        "season": season, "fixtures": rows, "finished": len(finished), "match_pages_downloaded": pages_done,
        "match_pages_missing": pages_failed, "espn_downloaded": espn_done, "espn_missing": espn_failed,
        "espn_unpaired": unpaired, "matches_stored": stored,
    }
    logger.info("la_liga %s: %s", season, summary)
    return summary


def sync_seasons(seasons: Iterable[str], workers: int = DEFAULT_WORKERS, rederive: bool = False) -> List[Dict[str, Any]]:
    return [sync_season(season, workers, rederive=rederive) for season in seasons]


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seasons", nargs="+", default=["2026_27"], help="season labels such as 2019_20 (default 2026_27)")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS, help="parallel requests (default 4)")
    parser.add_argument("--rederive", action="store_true",
                        help="rebuild the derived LALIGA player_stats/team_stats payloads of every finished match from the files on disk")
    args = parser.parse_args()
    try:
        with competition_lock(COMPETITION_KEY):
            results = sync_seasons(args.seasons, max(1, args.workers), args.rederive)
    except CompetitionSyncRunning:
        raise SystemExit(LOCK_EXIT_CODE)
    print("LALIGA_SYNC " + json.dumps(results, ensure_ascii=False))


if __name__ == "__main__":
    main()
