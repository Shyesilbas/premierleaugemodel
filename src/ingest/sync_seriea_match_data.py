"""Bring Serie A seasons up to date: fixtures from the Lega Serie A API, then per-match data from Lega, ESPN and Transfermarkt.

Usage: python3 -m src.ingest.sync_seriea_match_data --seasons 2019_20 2020_21 ... [--workers 4] [--rederive]

What it does, per season:
1. refreshes the fixture list, results and stadiums from the season's match list (``sync_competition_data`` with
   ``LegaSerieAProvider``; one request, a finished season is read once and kept);
2. for every finished match, downloads what is not on disk yet, ``--workers`` requests at a time: the Lega team
   statistics and lineups (corners, fouls, saves, offsides, shots for every season; throw-ins and the head coach from
   2023/24, xG from 2024/25; formation, roles, captain and nationality) and the ESPN match summary (per-player basics,
   events, venue, attendance, odds, the referee for part of the matches from 2022/23), ESPN events paired by kick-off
   and score (``espn_soccer``, cached in ``raw/espn/event_map.json``);
3. fills the referee ESPN leaves blank (every match before 2022/23, part of them after) from the Transfermarkt
   matchday pages (``transfermarkt_referees``, one page per matchday, read again only while a referee is missing) and
   gives each referee one spelling across both sources (``unify_referee_names``);
4. stores the payloads in ``external_match_payloads`` (provider ``LEGASERIEA`` kind ``match``, ``ESPN`` kind
   ``summary``) and the derived ``LEGASERIEA`` ``player_stats`` / ``team_stats`` (``derived_payloads``), fills the
   ``matches`` totals (corners, throw-ins, shots, shots on target, saves, fouls, cards) and the DraftKings odds.

Files already on disk are never fetched again, so closed seasons cost nothing after the first run. A match Lega has
neither statistics nor lineups for is remembered in ``raw/legaseriea/match_data_missing.json`` and not asked again.

Reads:  api-sdp.legaseriea.it (public, no key), site.api.espn.com (``ita.1``, no key), www.transfermarkt.com (matchday pages).
Writes: ``data/competitions/serie_a/raw/{legaseriea,espn,transfermarkt}/...`` and ``data/football.db``.
Needs:  nothing. Takes the competition lock and exits with code 3 when another Serie A sync is running.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

from src.competitions.registry import get_competition
from src.config import configure_logging
from src.ingest.derived_payloads import lega_opta_sides, lega_people, player_stats_from_espn, seriea_team_stats_payload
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
)
from src.ingest.providers.legaseriea import (
    COMPETITION_KEY,
    ESPN_LEAGUE,
    LEGA_PROVIDER,
    has_kickoff_time,
    is_finished,
    kickoff_utc,
    lineups_url,
    local_match_id,
    teamstats_url,
    trim_lineups,
    trim_teamstats,
)
from src.ingest.public_feeds import get_json
from src.ingest.raw_store import CompetitionSyncRunning, competition_lock, match_payload_path, provider_dir, season_file_path, write_json
from src.ingest.sync_laliga_match_data import match_totals

logger = logging.getLogger("sync_seriea_match_data")
LOCK_EXIT_CODE = 3
DEFAULT_WORKERS = 4
DERIVED_KINDS = ("player_stats", "team_stats")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def pairing_fixture(fixture: Dict[str, Any]) -> PairingFixture:
    home, away = fixture.get("home_team") or {}, fixture.get("away_team") or {}
    return PairingFixture(
        match_id=local_match_id(fixture["id"]), kickoff=kickoff_utc(fixture), home=home.get("name") or "",
        away=away.get("name") or "", home_score=fixture.get("home_score"), away_score=fixture.get("away_score"),
        timed=has_kickoff_time(fixture),
    )


# ---------------------------------------------------------------- Lega match data


def _missing_path():
    return provider_dir(COMPETITION_KEY, LEGA_PROVIDER) / "match_data_missing.json"


def _payload_path(fixture: Dict[str, Any]):
    return match_payload_path(COMPETITION_KEY, LEGA_PROVIDER, local_match_id(fixture["id"]), "match")


def _fetch_match_data(fixture: Dict[str, Any]) -> Tuple[int, str, bool]:
    season_id, lega_id = fixture["_season_id"], fixture["id"]
    teamstats = trim_teamstats(get_json(teamstats_url(season_id, lega_id), session()))
    lineups = trim_lineups(get_json(lineups_url(season_id, lega_id), session()))
    found = teamstats is not None or lineups is not None
    if found:
        write_json(_payload_path(fixture), {"id": lega_id, "season": fixture["_season"], "teamstats": teamstats, "lineups": lineups})
    return local_match_id(lega_id), "match", found


def fetch_match_data(finished: List[Dict[str, Any]], workers: int) -> Tuple[int, int]:
    missing = set(read_json(_missing_path()) or [])
    todo = [f for f in finished if f["id"] not in missing and not _payload_path(f).exists()]
    done, failed = run_parallel([(_fetch_match_data, f) for f in todo], workers)
    if failed:
        still = {f["id"] for f in todo if not _payload_path(f).exists()}
        write_json(_missing_path(), sorted(missing | still))
    return done, failed


# ---------------------------------------------------------------- referees


def fill_referees_from_transfermarkt(conn, competition_id: int, season: str, code: Optional[str]) -> int:
    """The referee of every finished match ESPN left without one (all before 2022/23, part after), from the
    Transfermarkt matchday pages."""
    if not code:
        return 0
    from src.ingest.transfermarkt_referees import season_referees

    rows = conn.execute(
        "SELECT match_id, gameweek, home_name, away_name FROM matches WHERE competition_id = ? AND season = ? "
        "AND status = 'COMPLETED' AND COALESCE(referee_name, '') = ''",
        (competition_id, season),
    ).fetchall()
    if not rows:
        return 0
    by_matchday: Dict[int, List[Dict[str, Any]]] = {}
    for match_id, gameweek, home, away in rows:
        by_matchday.setdefault(int(gameweek), []).append({"match_id": int(match_id), "home_name": home, "away_name": away})
    referees = season_referees(COMPETITION_KEY, code, season, by_matchday)
    for match_id, name in referees.items():
        conn.execute("UPDATE matches SET referee_name = ? WHERE match_id = ? AND COALESCE(referee_name, '') = ''", (name, match_id))
    return len(referees)


def _name_words(name: str) -> List[str]:
    from src.ingest.club_names import fold_text

    return fold_text(name).replace("-", " ").split()


def unify_referee_names(conn, competition_id: int) -> int:
    """ESPN and Transfermarkt spell some referees differently ("Alberto Ruben Arena" / "Alberto Arena"): a name whose
    words are all in another name with the same surname is one person; every match gets the spelling used most often."""
    counts = dict(conn.execute(
        "SELECT referee_name, COUNT(*) FROM matches WHERE competition_id = ? AND COALESCE(referee_name, '') <> '' GROUP BY referee_name",
        (competition_id,),
    ).fetchall())
    renamed = 0
    for name in sorted(counts, key=lambda n: counts[n]):
        words = _name_words(name)
        same = [other for other in counts if other != name and counts[other] >= counts[name]
                and _name_words(other)[-1:] == words[-1:]
                and (set(words) <= set(_name_words(other)) or set(_name_words(other)) <= set(words))]
        if len(same) != 1:
            continue
        renamed += conn.execute("UPDATE matches SET referee_name = ? WHERE competition_id = ? AND referee_name = ?",
                                (same[0], competition_id, name)).rowcount
        counts[same[0]] += counts.pop(name)
    return renamed


# ---------------------------------------------------------------- database


def store_match(conn, match_id: int, season: str, event_id: Optional[str]) -> bool:
    """Copy the files of one match into SQLite, with the derived player and team payloads; True when it had any payload."""
    from src.db.database import encode_payload

    page = read_json(match_payload_path(COMPETITION_KEY, LEGA_PROVIDER, match_id, "match"))
    espn = read_json(match_payload_path(COMPETITION_KEY, ESPN_PROVIDER, match_id, "summary"))
    row = conn.execute("SELECT home_id, away_id FROM matches WHERE match_id = ?", (match_id,)).fetchone()
    now = _now()
    payloads = [(LEGA_PROVIDER, "match", page, str((page or {}).get("id") or match_id)), (ESPN_PROVIDER, "summary", espn, event_id or "")]
    if row:
        match = {"home_id": row[0], "away_id": row[1]}
        payloads += [
            (LEGA_PROVIDER, "player_stats", player_stats_from_espn(match, espn, lega_people(page)), str(match_id)),
            (LEGA_PROVIDER, "team_stats", seriea_team_stats_payload(page, espn), str(match_id)),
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
    totals = match_totals({"stats": lega_opta_sides(page)}, espn, missing_is_zero=False)
    if totals:
        conn.execute(f"UPDATE matches SET {', '.join(f'{c} = ?' for c in totals)} WHERE match_id = ?", (*totals.values(), match_id))
    if espn and espn.get("venue"):  # Lega names the stadium; ESPN only fills a blank
        conn.execute("UPDATE matches SET ground_name = ? WHERE match_id = ? AND COALESCE(ground_name, '') = ''", (espn["venue"], match_id))
    if espn and espn.get("referee"):
        conn.execute("UPDATE matches SET referee_name = ? WHERE match_id = ? AND COALESCE(referee_name, '') = ''", (espn["referee"], match_id))
    store_odds(conn, match_id, season, event_id, espn, now)
    return stored


def _stored_kinds(conn, competition_id: int, season: str) -> Dict[int, set]:
    rows = conn.execute(
        "SELECT p.match_id, p.provider || ':' || p.kind FROM external_match_payloads p JOIN matches m ON m.match_id = p.match_id "
        "WHERE m.competition_id = ? AND m.season = ? AND p.provider IN (?, ?)",
        (competition_id, season, LEGA_PROVIDER, ESPN_PROVIDER),
    ).fetchall()
    out: Dict[int, set] = {}
    for match_id, kind in rows:
        out.setdefault(int(match_id), set()).add(kind)
    return out


COMPLETE_KINDS = {f"{ESPN_PROVIDER}:summary", f"{LEGA_PROVIDER}:match", *(f"{LEGA_PROVIDER}:{k}" for k in DERIVED_KINDS)}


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
        fixtures = read_json(season_file_path(COMPETITION_KEY, LEGA_PROVIDER.lower(), "fixtures", season)) or []
        finished = [f for f in fixtures if is_finished(f)]

        lega_done, lega_failed = fetch_match_data(finished, workers)
        event_map = load_event_map(COMPETITION_KEY)
        unpaired = pair_finished(COMPETITION_KEY, ESPN_LEAGUE, [pairing_fixture(f) for f in finished], event_map, workers)
        espn_tasks = summary_tasks(COMPETITION_KEY, ESPN_LEAGUE, [local_match_id(f["id"]) for f in finished], event_map)
        espn_done, espn_failed = run_parallel(espn_tasks, workers)

        have = _stored_kinds(conn, comp.id, season)
        missing = set(read_json(_missing_path()) or [])
        stored = 0
        for fixture in finished:
            match_id = local_match_id(fixture["id"])
            need = COMPLETE_KINDS - ({f"{LEGA_PROVIDER}:match"} if fixture["id"] in missing else set())
            if not rederive and need <= have.get(match_id, set()):
                continue
            stored += int(store_match(conn, match_id, season, event_map.get(str(match_id))))
        conn.commit()
        referees = fill_referees_from_transfermarkt(conn, comp.id, season, getattr(comp, "transfermarkt_code", None))
        unify_referee_names(conn, comp.id)
        conn.commit()
    finally:
        if own:
            conn.close()
    summary = {
        "season": season, "fixtures": rows, "finished": len(finished), "lega_downloaded": lega_done, "lega_missing": lega_failed,
        "espn_downloaded": espn_done, "espn_missing": espn_failed, "espn_unpaired": unpaired, "matches_stored": stored,
        "transfermarkt_referees": referees,
    }
    logger.info("serie_a %s: %s", season, summary)
    return summary


def sync_seasons(seasons: Iterable[str], workers: int = DEFAULT_WORKERS, rederive: bool = False) -> List[Dict[str, Any]]:
    return [sync_season(season, workers, rederive=rederive) for season in seasons]


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seasons", nargs="+", default=["2026_27"], help="season labels such as 2019_20 (default 2026_27)")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS, help="parallel requests (default 4)")
    parser.add_argument("--rederive", action="store_true",
                        help="rebuild the derived LEGASERIEA player_stats/team_stats payloads of every finished match from the files on disk")
    args = parser.parse_args()
    try:
        with competition_lock(COMPETITION_KEY):
            results = sync_seasons(args.seasons, max(1, args.workers), args.rederive)
    except CompetitionSyncRunning:
        raise SystemExit(LOCK_EXIT_CODE)
    print("SERIEA_SYNC " + json.dumps(results, ensure_ascii=False))


if __name__ == "__main__":
    main()
