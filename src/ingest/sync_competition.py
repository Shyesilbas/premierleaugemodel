"""Bring one competition's data up to date; what the "Veri güncelle" button runs outside the Premier League.

Usage: python3 -m src.ingest.sync_competition --competition <competition_key> --season 2026_27

What it does for a UEFA cup (the Premier League has its own pipeline, ``sync_season_data``): refreshes fixtures, results
and the official table from UEFA (``sync_competition_data``), then the team and player statistics of every finished
match that does not have them yet (``sync_uefa_match_stats``). Everything comes from UEFA's public feeds: no key, no cost.
For the Bundesliga it runs ``sync_bundesliga_match_data`` for the season (DFL fixtures and statistics, ESPN summary),
for La Liga ``sync_laliga_match_data`` (LaLiga gameweeks and match pages, ESPN summary), for Serie A
``sync_seriea_match_data`` (Lega Serie A API, ESPN summary, Transfermarkt referees before 2022/23), for Ligue 1
``sync_ligue1_match_data`` (LFP API, ESPN summary).

Reads:  UEFA match, standings and matchstats APIs; for the Bundesliga the DFL and ESPN feeds; for La Liga laliga.com and ESPN; for Serie A
the Lega Serie A API, ESPN and Transfermarkt; for Ligue 1 the LFP API and ESPN.
Writes: ``data/competitions/<key>/raw/uefa/...`` and ``data/football.db``.
Needs:  nothing. Takes a per-competition lock, prints one ``SYNC_RESULT`` line for the API (``matches``: what received new
        data; ``failed_downloads``; ``warnings``: finished matches whose statistics UEFA has not published yet), and exits
        with code 3 when another sync of the same competition is running.
"""

from __future__ import annotations

import argparse
import json
import logging
from typing import Any, Dict, List

from src.competitions.registry import get_competition
from src.config import configure_logging
from src.ingest.raw_store import CompetitionSyncRunning, competition_lock

logger = logging.getLogger("sync_competition")
LOCK_EXIT_CODE = 3


def sync_uefa_cup(competition_key: str, season: str) -> Dict[str, Any]:
    from src.competitions.registry import get_competition as comp_for
    from src.db.database import ensure_external_payload_tables, get_db, init_db
    from src.ingest.sync_competition_data import sync_competition_season
    from src.ingest.sync_uefa_match_stats import missing_player_stats, sync_match_stats

    init_db()
    rows = sync_competition_season(competition_key, season)
    matches: List[str] = [f"{rows} maç güncellendi"] if rows else []
    warnings: List[str] = []
    comp = comp_for(competition_key)
    conn = get_db()
    try:
        ensure_external_payload_tables(conn)
        stored: List[str] = []
        sync_match_stats(conn, competition_key, comp.id, season, stored_matches=stored)
        matches += stored
        missing = missing_player_stats(conn, comp.id, season)
        if missing:
            warnings.append(f"{missing} oynanmış maçın istatistikleri UEFA tarafından henüz yayımlanmadı; daha sonra tekrar deneyin.")
    finally:
        conn.close()
    return {"matches": matches, "failed_downloads": 0, "warnings": warnings}


def sync_bundesliga(season: str) -> Dict[str, Any]:
    from src.ingest.sync_bundesliga_match_data import sync_season

    result = sync_season(season)
    matches: List[str] = []
    if result["fixtures"]:
        matches.append(f"{result['fixtures']} maç güncellendi")
    if result["matches_stored"]:
        matches.append(f"{result['matches_stored']} maçın istatistikleri kaydedildi")
    warnings: List[str] = []
    missing = result["dfl_missing"] + result["espn_missing"] + result["espn_unpaired"]
    if missing:
        warnings.append(f"{missing} maç verisi henüz yayımlanmadı ya da eşleşmedi; daha sonra tekrar deneyin.")
    return {"matches": matches, "failed_downloads": 0, "warnings": warnings}


def sync_laliga(season: str) -> Dict[str, Any]:
    from src.ingest.sync_laliga_match_data import sync_season

    result = sync_season(season)
    matches: List[str] = []
    if result["fixtures"]:
        matches.append(f"{result['fixtures']} maç güncellendi")
    if result["matches_stored"]:
        matches.append(f"{result['matches_stored']} maçın istatistikleri kaydedildi")
    warnings: List[str] = []
    missing = result["espn_missing"] + result["espn_unpaired"]
    if missing:
        warnings.append(f"{missing} maç verisi henüz yayımlanmadı ya da eşleşmedi; daha sonra tekrar deneyin.")
    return {"matches": matches, "failed_downloads": 0, "warnings": warnings}


def sync_ligue1(season: str) -> Dict[str, Any]:
    from src.ingest.sync_ligue1_match_data import sync_season

    result = sync_season(season)
    matches: List[str] = []
    if result["fixtures"]:
        matches.append(f"{result['fixtures']} maç güncellendi")
    if result["matches_stored"]:
        matches.append(f"{result['matches_stored']} maçın istatistikleri kaydedildi")
    warnings: List[str] = []
    missing = result["espn_missing"] + result["espn_unpaired"] + result["lfp_missing"]
    if missing:
        warnings.append(f"{missing} maç verisi henüz yayımlanmadı ya da eşleşmedi; daha sonra tekrar deneyin.")
    return {"matches": matches, "failed_downloads": 0, "warnings": warnings}


def sync_seriea(season: str) -> Dict[str, Any]:
    from src.ingest.sync_seriea_match_data import sync_season

    result = sync_season(season)
    matches: List[str] = []
    if result["fixtures"]:
        matches.append(f"{result['fixtures']} maç güncellendi")
    if result["matches_stored"]:
        matches.append(f"{result['matches_stored']} maçın istatistikleri kaydedildi")
    warnings: List[str] = []
    missing = result["espn_missing"] + result["espn_unpaired"]
    if missing:
        warnings.append(f"{missing} maç verisi henüz yayımlanmadı ya da eşleşmedi; daha sonra tekrar deneyin.")
    return {"matches": matches, "failed_downloads": 0, "warnings": warnings}


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--competition", required=True, help="competition key from config/competitions.yaml (not premier_league)")
    parser.add_argument("--season", required=True, help="season label such as 2026_27")
    args = parser.parse_args()
    comp = get_competition(args.competition)
    try:
        with competition_lock(comp.key):
            if comp.provider == "uefa":
                result = sync_uefa_cup(comp.key, args.season)
            elif comp.provider == "bundesliga":
                result = sync_bundesliga(args.season)
            elif comp.provider == "laliga":
                result = sync_laliga(args.season)
            elif comp.provider == "legaseriea":
                result = sync_seriea(args.season)
            elif comp.provider == "lfp":
                result = sync_ligue1(args.season)
            else:
                raise SystemExit(f"{comp.key}: bu turnuva kendi boru hattıyla güncellenir (sync_season_data).")
    except CompetitionSyncRunning:
        raise SystemExit(LOCK_EXIT_CODE)
    print("SYNC_RESULT " + json.dumps(result, ensure_ascii=False))
    if result["failed_downloads"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
