"""Bring Ligue 1 seasons up to date: fixtures and per-match data from the LFP API, players and events from ESPN.

Usage: python3 -m src.ingest.sync_ligue1_match_data --seasons 2019_20 2020_21 ... [--workers 4] [--rederive]

What it does, per season:
1. refreshes the fixture list and results from the LFP calendar and matchday lists (``sync_competition_data`` with
   ``LFPProvider``; one request per matchday, a finished season is read once and kept);
2. for every finished match, downloads what is not on disk yet, ``--workers`` requests at a time: the LFP match document
   (officials, stadium, managers from 2021/22, formation, per-player Opta statistics for every season, team totals,
   xG from 2024/25) and the ESPN match summary (players, minutes, events, attendance, odds), ESPN events paired by
   kick-off and score (``espn_soccer``, cached in ``raw/espn/event_map.json``); a postponed match keeps its original
   date in the LFP lists, so one ESPN does not have on that day is looked up on the LFP document's ``startDate`` and
   the date ESPN confirms is kept in ``raw/lfp/moved_kickoffs.json`` for the fixture row;
3. stores the payloads in ``external_match_payloads`` (provider ``LFP`` kind ``match``, ``ESPN`` kind ``summary``) and
   the derived ``LFP`` ``player_stats`` / ``team_stats`` (``derived_payloads``: ESPN rows completed with LFP's Opta
   counts by shirt number; team totals summed from the players), fills the referee and stadium from LFP, the
   ``matches`` totals (corners, shots, shots on target, saves, fouls, cards, throw-ins) and the DraftKings odds.

Files already on disk are never fetched again, so closed seasons cost nothing after the first run. A match LFP has no
document for is remembered in ``raw/lfp/match_data_missing.json`` and not asked again.

Reads:  ma-api.ligue1.fr (public, no key), site.api.espn.com (``fra.1``, no key).
Writes: ``data/competitions/ligue_1/raw/{lfp,espn}/...`` and ``data/football.db``.
Needs:  nothing. Takes the competition lock and exits with code 3 when another Ligue 1 sync is running.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src.competitions.registry import get_competition
from src.config import configure_logging
from src.ingest.derived_payloads import ligue1_team_stats_payload, lfp_opta_sides, player_stats_from_espn_and_lfp
from src.ingest.espn_soccer import (
    ESPN_PROVIDER,
    PairingFixture,
    load_event_map,
    pair_finished,
    read_json,
    run_parallel,
    store_odds,
    summary_tasks,
)
from src.ingest.providers.lfp import (
    COMPETITION_KEY,
    ESPN_LEAGUE,
    LFP_PROVIDER,
    fetch_match,
    has_kickoff_time,
    is_finished,
    kickoff_utc,
    local_match_id,
    moved_kickoffs,
    moved_kickoffs_path,
)
from src.ingest.raw_store import CompetitionSyncRunning, competition_lock, match_payload_path, provider_dir, season_file_path, write_json
from src.ingest.sync_laliga_match_data import match_totals
from src.ingest.sync_seriea_match_data import unify_referee_names

logger = logging.getLogger("sync_ligue1_match_data")
LOCK_EXIT_CODE = 3
DEFAULT_WORKERS = 4
DERIVED_KINDS = ("player_stats", "team_stats")
REFEREE_TYPE = 1  # LFP officials: 1 referee, 2-3 assistants, 4 fourth official, 6-7 video


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def pairing_fixture(fixture: Dict[str, Any], kickoff: Optional[datetime] = None) -> PairingFixture:
    home, away = fixture.get("home_team") or {}, fixture.get("away_team") or {}
    return PairingFixture(
        match_id=local_match_id(fixture["id"]), kickoff=kickoff or kickoff_utc(fixture), home=home.get("name") or "",
        away=away.get("name") or "", home_score=fixture.get("home_score"), away_score=fixture.get("away_score"),
        timed=has_kickoff_time(fixture),
    )


# ---------------------------------------------------------------- LFP match documents


MOVED_MIN_HOURS = 3


def _quarter_hour(when: datetime) -> datetime:
    minutes = round((when.hour * 60 + when.minute + when.second / 60) / 15) * 15
    return when.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=minutes)


def _start_date(fixture: Dict[str, Any]) -> Optional[datetime]:
    """The match document's ``startDate`` when it is more than a few hours away from the listed kick-off."""
    page = read_json(_payload_path(fixture))
    raw = (page or {}).get("startDate")
    listed = kickoff_utc(fixture)
    if not raw or listed is None:
        return None
    start = datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc)
    start = _quarter_hour(start)  # ``startDate`` is the first whistle (20:01:11), the schedule is on the quarter hour
    return start if abs((start - listed).total_seconds()) > MOVED_MIN_HOURS * 3600 else None


def pair_moved(finished: List[Dict[str, Any]], event_map: Dict[str, str], workers: int) -> Tuple[int, int]:
    """Second pairing pass for postponed matches: the matchday lists keep the original date, so a finished match ESPN
    did not have on that day is looked up on its ``startDate`` day. A date ESPN confirms is saved to
    ``raw/lfp/moved_kickoffs.json`` and used for the fixture row. Returns (still unpaired, newly moved)."""
    tried = {}
    for fixture in finished:
        if str(local_match_id(fixture["id"])) in event_map:
            continue
        start = _start_date(fixture)
        if start is not None:
            tried[fixture["id"]] = (fixture, start)
    left = sum(1 for f in finished if str(local_match_id(f["id"])) not in event_map) - len(tried)
    if not tried:
        return left, 0
    left += pair_finished(COMPETITION_KEY, ESPN_LEAGUE, [pairing_fixture(f, start) for f, start in tried.values()], event_map, workers)
    moved = moved_kickoffs()
    added = {lfp_id: start.isoformat().replace("+00:00", "Z") for lfp_id, (f, start) in tried.items()
             if str(local_match_id(f["id"])) in event_map and lfp_id not in moved}
    if added:
        write_json(moved_kickoffs_path(), {**moved, **added})
    return left, len(added)


def _missing_path():
    return provider_dir(COMPETITION_KEY, LFP_PROVIDER) / "match_data_missing.json"


def _payload_path(fixture: Dict[str, Any]):
    return match_payload_path(COMPETITION_KEY, LFP_PROVIDER, local_match_id(fixture["id"]), "match")


def _fetch_match_data(fixture: Dict[str, Any]) -> Tuple[int, str, bool]:
    page = fetch_match(fixture["id"])
    if page is not None:
        write_json(_payload_path(fixture), page)
    return local_match_id(fixture["id"]), "match", page is not None


def fetch_match_data(finished: List[Dict[str, Any]], workers: int) -> Tuple[int, int]:
    missing = set(read_json(_missing_path()) or [])
    todo = [f for f in finished if f["id"] not in missing and not _payload_path(f).exists()]
    done, failed = run_parallel([(_fetch_match_data, f) for f in todo], workers)
    if failed:
        still = {f["id"] for f in todo if not _payload_path(f).exists()}
        write_json(_missing_path(), sorted(missing | still))
    return done, failed


def referee_name(page: Optional[Dict[str, Any]]) -> Optional[str]:
    """The referee from the LFP officials, in the spelling the other leagues use ("Willy DELAJOD" -> "Willy Delajod")."""
    official = next((o for o in (page or {}).get("officials") or [] if o.get("type") == REFEREE_TYPE and o.get("name")), None)
    if not official:
        return None
    return " ".join(word if not word.isupper() else word.title() for word in official["name"].split())


def stadium_name(page: Optional[Dict[str, Any]]) -> Optional[str]:
    """LFP writes stadiums in capitals ("STADE LOUIS-II"); title case keeps Roman numerals ("Stade Louis-II")."""
    name = ((page or {}).get("stadium") or {}).get("name")
    if not name or not name.isupper():
        return name
    return re.sub(r"\b(I{1,3}|IV|V|VI{1,3})\b", lambda m: m.group(0).upper(), name.title(), flags=re.IGNORECASE)


# ---------------------------------------------------------------- database


def store_match(conn, match_id: int, season: str, event_id: Optional[str]) -> bool:
    """Copy the files of one match into SQLite, with the derived player and team payloads; True when it had any payload."""
    from src.db.database import encode_payload

    page = read_json(match_payload_path(COMPETITION_KEY, LFP_PROVIDER, match_id, "match"))
    espn = read_json(match_payload_path(COMPETITION_KEY, ESPN_PROVIDER, match_id, "summary"))
    row = conn.execute("SELECT home_id, away_id FROM matches WHERE match_id = ?", (match_id,)).fetchone()
    now = _now()
    payloads = [(LFP_PROVIDER, "match", page, str((page or {}).get("id") or match_id)), (ESPN_PROVIDER, "summary", espn, event_id or "")]
    if row:
        match = {"home_id": row[0], "away_id": row[1]}
        payloads += [
            (LFP_PROVIDER, "player_stats", player_stats_from_espn_and_lfp(match, espn, page), str(match_id)),
            (LFP_PROVIDER, "team_stats", ligue1_team_stats_payload(page, espn), str(match_id)),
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
    totals = match_totals({"stats": lfp_opta_sides(page)}, espn, missing_is_zero=True)
    if totals:
        conn.execute(f"UPDATE matches SET {', '.join(f'{c} = ?' for c in totals)} WHERE match_id = ?", (*totals.values(), match_id))
    stadium = stadium_name(page) or (espn or {}).get("venue")
    if stadium:
        conn.execute("UPDATE matches SET ground_name = ? WHERE match_id = ? AND COALESCE(ground_name, '') = ''", (stadium, match_id))
    referee = referee_name(page) or (espn or {}).get("referee")
    if referee:
        conn.execute("UPDATE matches SET referee_name = ? WHERE match_id = ? AND COALESCE(referee_name, '') = ''", (referee, match_id))
    store_odds(conn, match_id, season, event_id, espn, now)
    return stored


def _stored_kinds(conn, competition_id: int, season: str) -> Dict[int, set]:
    rows = conn.execute(
        "SELECT p.match_id, p.provider || ':' || p.kind FROM external_match_payloads p JOIN matches m ON m.match_id = p.match_id "
        "WHERE m.competition_id = ? AND m.season = ? AND p.provider IN (?, ?)",
        (competition_id, season, LFP_PROVIDER, ESPN_PROVIDER),
    ).fetchall()
    out: Dict[int, set] = {}
    for match_id, kind in rows:
        out.setdefault(int(match_id), set()).add(kind)
    return out


COMPLETE_KINDS = {f"{ESPN_PROVIDER}:summary", f"{LFP_PROVIDER}:match", *(f"{LFP_PROVIDER}:{k}" for k in DERIVED_KINDS)}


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
        fixtures = read_json(season_file_path(COMPETITION_KEY, LFP_PROVIDER.lower(), "fixtures", season)) or []
        finished = [f for f in fixtures if is_finished(f)]

        lfp_done, lfp_failed = fetch_match_data(finished, workers)
        event_map = load_event_map(COMPETITION_KEY)
        unpaired = pair_finished(COMPETITION_KEY, ESPN_LEAGUE, [pairing_fixture(f) for f in finished], event_map, workers)
        if unpaired:
            unpaired, newly_moved = pair_moved(finished, event_map, workers)
            if newly_moved:
                rows = sync_competition_season(COMPETITION_KEY, season, conn)  # rewrite the rows with the real dates
        espn_tasks = summary_tasks(COMPETITION_KEY, ESPN_LEAGUE, [local_match_id(f["id"]) for f in finished], event_map)
        espn_done, espn_failed = run_parallel(espn_tasks, workers)

        have = _stored_kinds(conn, comp.id, season)
        missing = set(read_json(_missing_path()) or [])
        stored = 0
        for fixture in finished:
            match_id = local_match_id(fixture["id"])
            need = COMPLETE_KINDS - ({f"{LFP_PROVIDER}:match"} if fixture["id"] in missing else set())
            if not rederive and need <= have.get(match_id, set()):
                continue
            stored += int(store_match(conn, match_id, season, event_map.get(str(match_id))))
        conn.commit()
        unify_referee_names(conn, comp.id)
        conn.commit()
    finally:
        if own:
            conn.close()
    summary = {
        "season": season, "fixtures": rows, "finished": len(finished), "lfp_downloaded": lfp_done, "lfp_missing": lfp_failed,
        "espn_downloaded": espn_done, "espn_missing": espn_failed, "espn_unpaired": unpaired, "matches_stored": stored,
    }
    logger.info("ligue_1 %s: %s", season, summary)
    return summary


def sync_seasons(seasons: Iterable[str], workers: int = DEFAULT_WORKERS, rederive: bool = False) -> List[Dict[str, Any]]:
    return [sync_season(season, workers, rederive=rederive) for season in seasons]


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seasons", nargs="+", default=["2026_27"], help="season labels such as 2019_20 (default 2026_27)")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS, help="parallel requests (default 4)")
    parser.add_argument("--rederive", action="store_true",
                        help="rebuild the derived LFP player_stats/team_stats payloads of every finished match from the files on disk")
    args = parser.parse_args()
    try:
        with competition_lock(COMPETITION_KEY):
            results = sync_seasons(args.seasons, max(1, args.workers), args.rederive)
    except CompetitionSyncRunning:
        raise SystemExit(LOCK_EXIT_CODE)
    print("LIGUE1_SYNC " + json.dumps(results, ensure_ascii=False))


if __name__ == "__main__":
    main()
