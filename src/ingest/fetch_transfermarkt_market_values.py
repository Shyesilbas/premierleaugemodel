#!/usr/bin/env python3
"""
Fetch Transfermarkt squad & player market values for 2026_27 Premier League teams, straight from transfermarkt.com:
the league overview page (club value, squad size, average) and each club's squad page (players), parsed with the
national-league fetcher's parsers (``fetch_transfermarkt_league``). Pages are saved under
``data/competitions/premier_league/raw/transfermarkt/competition/`` and fetched again on every run (current values).
Stores data in SQLite (team_market_values, player_market_values) and data/competitions/premier_league/processed/market_values_2026_27.json.
"""

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

logger = logging.getLogger("fetch_tm_market_values")

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # lets `python3 src/...py` import src.config
from src.config import PROCESSED_DIR, configure_logging  # noqa: E402
from src.db.database import ensure_market_value_tables, get_db  # noqa: E402

JSON_OUT_PATH = PROCESSED_DIR / "market_values_2026_27.json"

TM_COMPETITION_CODE = "GB1"
CURRENT_SEASON = "2026_27"

# Explicit mapping between Transfermarkt club IDs and Premier League Pulse IDs
TM_CLUB_MAPPING = {
    281: {"pulse_id": 11, "name": "Manchester City", "abbr": "MCI"},
    11: {"pulse_id": 1, "name": "Arsenal", "abbr": "ARS"},
    631: {"pulse_id": 4, "name": "Chelsea", "abbr": "CHE"},
    31: {"pulse_id": 10, "name": "Liverpool", "abbr": "LIV"},
    985: {"pulse_id": 12, "name": "Manchester United", "abbr": "MUN"},
    148: {"pulse_id": 21, "name": "Tottenham Hotspur", "abbr": "TOT"},
    762: {"pulse_id": 23, "name": "Newcastle United", "abbr": "NEW"},
    1237: {"pulse_id": 131, "name": "Brighton & Hove Albion", "abbr": "BHA"},
    1148: {"pulse_id": 130, "name": "Brentford", "abbr": "BRE"},
    405: {"pulse_id": 2, "name": "Aston Villa", "abbr": "AVL"},
    989: {"pulse_id": 127, "name": "Bournemouth", "abbr": "BOU"},
    873: {"pulse_id": 6, "name": "Crystal Palace", "abbr": "CRY"},
    703: {"pulse_id": 15, "name": "Nottingham Forest", "abbr": "NFO"},
    289: {"pulse_id": 29, "name": "Sunderland", "abbr": "SUN"},
    399: {"pulse_id": 9, "name": "Leeds United", "abbr": "LEE"},
    29: {"pulse_id": 7, "name": "Everton", "abbr": "EVE"},
    931: {"pulse_id": 34, "name": "Fulham", "abbr": "FUL"},
    677: {"pulse_id": 8, "name": "Ipswich Town", "abbr": "IPS"},
    990: {"pulse_id": 5, "name": "Coventry City", "abbr": "COV"},
    3008: {"pulse_id": 41, "name": "Hull City", "abbr": "HUL"},
    1031: {"pulse_id": 163, "name": "Luton Town", "abbr": "LUT"},
    350: {"pulse_id": 18, "name": "Sheffield United", "abbr": "SHU"},
    180: {"pulse_id": 20, "name": "Southampton", "abbr": "SOU"},
    1003: {"pulse_id": 26, "name": "Leicester City", "abbr": "LEI"},
    1132: {"pulse_id": 43, "name": "Burnley", "abbr": "BUR"},
    543: {"pulse_id": 38, "name": "Wolverhampton Wanderers", "abbr": "WOL"},
    379: {"pulse_id": 25, "name": "West Ham United", "abbr": "WHU"},
}


def init_market_value_tables(conn: sqlite3.Connection) -> None:
    """Create team and player market value tables if they don't exist (shared schema, see src/db/database.py)."""
    ensure_market_value_tables(conn)


def fetch_historical_seasons_market_values(conn: sqlite3.Connection) -> int:
    """Season-end Transfermarkt squad values of the closed seasons 2022/23-2025/26 from the league overview pages."""
    from src.ingest.fetch_transfermarkt_league import BASE, Client, parse_clubs

    seasons = [
        (2022, "2022_23"),
        (2023, "2023_24"),
        (2024, "2024_25"),
        (2025, "2025_26")
    ]
    now_utc = datetime.now(timezone.utc).isoformat()
    total_inserted = 0
    client = Client()

    for s_year, s_str in seasons:
        logger.info(f"Fetching historical market values for season {s_str} ({s_year})...")
        page = client.get(f"{BASE}/premier-league/startseite/wettbewerb/{TM_COMPETITION_CODE}/plus/?saison_id={s_year}")
        clubs = parse_clubs(page or "", s_year)
        logger.info(f"   -> Parsed {len(clubs)} clubs for {s_str}")

        for club in clubs:
            tm_id = club["tm_club_id"]
            meta = TM_CLUB_MAPPING.get(tm_id)
            if not meta:
                logger.warning(f"Unmapped club {tm_id}: {club['tm_name']}")
                continue
            if club["market_value"] is None:
                continue
            entry = {
                "team_id": meta["pulse_id"],
                "tm_club_id": tm_id,
                "name": meta["name"],
                "season": s_str,
                "market_value": club["market_value"],
                "market_value_eur": round(club["market_value"] / 1_000_000.0, 2),
                "squad_size": club["squad_size"],
                "avg_market_value_eur": round((club["avg_market_value"] or 0) / 1_000_000.0, 2),
                "updated_at": now_utc,
            }
            conn.execute("""
                INSERT INTO team_market_values (
                    team_id, tm_club_id, name, season, market_value,
                    market_value_eur, squad_size, avg_market_value_eur, updated_at
                ) VALUES (
                    :team_id, :tm_club_id, :name, :season, :market_value,
                    :market_value_eur, :squad_size, :avg_market_value_eur, :updated_at
                ) ON CONFLICT(team_id, season) DO UPDATE SET
                    market_value = excluded.market_value,
                    market_value_eur = excluded.market_value_eur,
                    squad_size = excluded.squad_size,
                    avg_market_value_eur = excluded.avg_market_value_eur,
                    updated_at = excluded.updated_at
            """, entry)
            total_inserted += 1
        conn.commit()

    return total_inserted


def run_pipeline() -> None:
    logger.info("Starting Transfermarkt market values ingestion for 2026_27 season...")
    conn = get_db()
    init_market_value_tables(conn)

    # 1. Fetch Historical Seasons (2022-2026)
    hist_inserted = fetch_historical_seasons_market_values(conn)
    logger.info(f"Historical market values ingestion done: {hist_inserted} records saved.")

    teams_data: List[Dict[str, Any]] = []
    players_data: List[Dict[str, Any]] = []
    now_utc = datetime.now(timezone.utc).isoformat()

    from src.ingest.fetch_transfermarkt_league import BASE, Client, parse_clubs, parse_squad, write_text
    from src.ingest.raw_store import provider_dir

    raw = provider_dir("premier_league", "transfermarkt") / "competition"
    client = Client()
    start_year = int(CURRENT_SEASON[:4])
    overview = client.get(f"{BASE}/premier-league/startseite/wettbewerb/{TM_COMPETITION_CODE}/plus/?saison_id={start_year}")
    if not overview:
        raise RuntimeError("no Premier League overview page from transfermarkt.com")
    write_text(raw / f"{CURRENT_SEASON}_clubs.html", overview)
    clubs = [club for club in parse_clubs(overview, start_year) if club["tm_club_id"] in TM_CLUB_MAPPING]
    unmapped = [club["tm_name"] for club in parse_clubs(overview, start_year) if club["tm_club_id"] not in TM_CLUB_MAPPING]
    if unmapped:
        logger.warning(f"Clubs without a PulseLive id in TM_CLUB_MAPPING (skipped): {unmapped}")
    total_clubs = len(clubs)

    for idx, club in enumerate(clubs, 1):
        tm_club_id = club["tm_club_id"]
        meta = TM_CLUB_MAPPING[tm_club_id]
        pulse_id = meta["pulse_id"]
        club_name = meta["name"]
        logger.info(f"[{idx}/{total_clubs}] Fetching {club_name} (TM ID: {tm_club_id}, Pulse ID: {pulse_id})...")

        # Squad players from the club's squad page (detailed view)
        page = client.get(f"{BASE}/club/kader/verein/{tm_club_id}/saison_id/{start_year}/plus/1")
        if page:
            write_text(raw / f"{CURRENT_SEASON}_squad_{tm_club_id}.html", page)
        raw_players = parse_squad(page or "")
        logger.info(f"   -> Retrieved {len(raw_players)} players for {club_name}")

        for p in raw_players:
            p_raw_mv = p["market_value"] or 0
            p_entry = {
                "player_id": p["tm_player_id"],
                "team_id": pulse_id,
                "name": p["name"],
                "position": p["position"] or "",
                "market_value": p_raw_mv,
                "market_value_eur": round(p_raw_mv / 1_000_000.0, 2),
                "age": p["age"],
                "nationality": p["nationality"],
                "season": CURRENT_SEASON,
                "updated_at": now_utc,
            }
            players_data.append(p_entry)

            conn.execute("""
                INSERT INTO player_market_values (player_id, team_id, name, position, market_value, market_value_eur, age, nationality, season, updated_at)
                VALUES (:player_id, :team_id, :name, :position, :market_value, :market_value_eur, :age, :nationality, :season, :updated_at)
                ON CONFLICT(player_id, season) DO UPDATE SET
                    team_id = excluded.team_id,
                    name = excluded.name,
                    position = excluded.position,
                    market_value = excluded.market_value,
                    market_value_eur = excluded.market_value_eur,
                    age = excluded.age,
                    nationality = excluded.nationality,
                    updated_at = excluded.updated_at
            """, p_entry)

        # The overview page rounds a club over a billion to three digits (EUR 1.38bn); the sum of the squad's
        # player values is exact (equal to the club profile's value), so it is used whenever the squad parsed.
        values = [p["market_value"] or 0 for p in raw_players]
        raw_mv = sum(values) if raw_players else (club["market_value"] or 0)
        squad_size = len(raw_players) or club["squad_size"] or 0
        mv_eur_m = round(raw_mv / 1_000_000.0, 2)
        avg_mv_eur_m = round(mv_eur_m / squad_size, 2) if squad_size else 0.0

        team_entry = {
            "team_id": pulse_id,
            "tm_club_id": tm_club_id,
            "name": club_name,
            "season": CURRENT_SEASON,
            "market_value": raw_mv,
            "market_value_eur": mv_eur_m,
            "squad_size": squad_size,
            "avg_market_value_eur": avg_mv_eur_m,
            "updated_at": now_utc,
        }
        teams_data.append(team_entry)

        # Upsert into team_market_values
        conn.execute("""
            INSERT INTO team_market_values (team_id, tm_club_id, name, season, market_value, market_value_eur, squad_size, avg_market_value_eur, updated_at)
            VALUES (:team_id, :tm_club_id, :name, :season, :market_value, :market_value_eur, :squad_size, :avg_market_value_eur, :updated_at)
            ON CONFLICT(team_id, season) DO UPDATE SET
                market_value = excluded.market_value,
                market_value_eur = excluded.market_value_eur,
                squad_size = excluded.squad_size,
                avg_market_value_eur = excluded.avg_market_value_eur,
                updated_at = excluded.updated_at
        """, team_entry)

        conn.commit()
    logger.info(f"transfermarkt.com requests: {client.requests}, HTTP status: {dict(client.status)}")

    # Save complete snapshot JSON
    JSON_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(JSON_OUT_PATH, "w", encoding="utf-8") as f:
        json.dump({"updated_at": now_utc, "teams": teams_data, "players_count": len(players_data), "players": players_data}, f, indent=2, ensure_ascii=False)

    logger.info(f"Done! Successfully saved {len(teams_data)} teams and {len(players_data)} players market values.")
    conn.close()


if __name__ == "__main__":
    configure_logging()
    run_pipeline()
