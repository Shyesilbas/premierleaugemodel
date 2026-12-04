"""Team and player statistics of every finished UCL/UEL match, from UEFA's public feeds (no key, no cost).

Usage:
    python3 -m src.ingest.sync_uefa_match_stats --competition champions_league --season 2026_27
    python3 -m src.ingest.sync_uefa_match_stats --competition europa_league --season all --workers 4

Reads:  ``https://match.uefa.com/v5/matches/{id}/lineups`` (who started, names, shirts, positions, photos, coach),
        ``https://matchstats.uefa.com/v2/team-statistics/{id}`` and ``.../v2/player-statistics/{id}`` (the feeds
        uefa.com renders: possession, passes, shots, tackles, distance covered; per player minutes, goals, assists,
        passes, tackles, top speed). UEFA match ids are the local match ids, so no name matching is needed.
Writes: compact payloads (a few dozen numbers per team and player, not the 1 MB raw feed) to
        ``external_match_payloads`` with provider ``UEFA`` and kinds ``team_stats`` and ``player_stats``, a copy under
        ``data/competitions/<key>/raw/uefa/matches/``, and the headline totals (corners, shots, saves, cards, fouls,
        throw-ins) into the ``matches`` row.
Needs:  nothing. Runs are resumable: matches that already have both payloads are skipped unless ``--refresh``.
        The feeds carry no xG and no player ratings; those fields stay empty.
"""

from __future__ import annotations

import argparse
import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from src.ingest.providers.uefa import UEFA_MATCH_API
from src.ingest.raw_store import match_payload_path, write_json

logger = logging.getLogger("sync_uefa_match_stats")

PROVIDER = "UEFA"
MATCHSTATS_API = "https://matchstats.uefa.com/v2"
KINDS = ("team_stats", "player_stats")
POSITION_CODES = {"GOALKEEPER": "G", "DEFENDER": "D", "MIDFIELDER": "M", "FORWARD": "F"}

# UEFA statistic name -> key stored per team. Only what the match page, stats tab and team totals use.
TEAM_KEYS = {
    "ball_possession": "possession",
    "attempts": "shots",
    "attempts_on_target": "shots_on_target",
    "attempts_off_target": "shots_off_target",
    "attempts_blocked": "shots_blocked",
    "goals": "goals",
    "assists": "assists",
    "corners": "corners",
    "offsides": "offsides",
    "passes_attempted": "passes",
    "passes_completed": "passes_completed",
    "passes_accuracy": "pass_accuracy",
    "key_passes": "key_passes",
    "cross_attempted": "crosses",
    "cross_completed": "crosses_completed",
    "dribbling": "dribbles",
    "dribbling_successful": "dribbles_completed",
    "tackles": "tackles",
    "tackles_won": "tackles_won",
    "clearance_completed": "clearances",
    "recovered_ball": "recoveries",
    "saves": "saves",
    "fouls_committed": "fouls",
    "fouls_suffered": "fouls_suffered",
    "yellow_cards": "yellow_cards",
    "red_cards": "red_cards",
    "throw_ins": "throw_ins",
    "free_kick": "free_kicks",
    "distance_covered": "distance_km",
}


def build_session() -> requests.Session:
    sess = requests.Session()
    sess.headers.update({"Accept": "application/json", "User-Agent": "Mozilla/5.0 PremierLeagueModelApp/1.0"})
    retry = Retry(total=4, backoff_factor=1.0, status_forcelist=[429, 500, 502, 503, 504], allowed_methods=["GET"])
    sess.mount("https://", HTTPAdapter(max_retries=retry, pool_maxsize=16))
    return sess


def _num(value: Any) -> Optional[float]:
    """UEFA sends numbers as strings; lists (heatmaps) and blanks are not numbers."""
    if value is None or isinstance(value, (list, dict)):
        return None
    try:
        number = float(str(value).strip())
    except ValueError:
        return None
    return int(number) if number.is_integer() else round(number, 3)


def _stat_map(entry: Dict[str, Any]) -> Dict[str, Any]:
    return {s.get("name"): s.get("value") for s in entry.get("statistics") or []}


def compact_team_stats(raw: List[Dict[str, Any]], home_id: int, away_id: int) -> Optional[Dict[str, Dict[str, Any]]]:
    """{"home": {...}, "away": {...}} with the keys of ``TEAM_KEYS``; None when the feed has no row for a side."""
    by_team = {str(entry.get("teamId")): _stat_map(entry) for entry in raw or []}
    sides = {}
    for side, team_id in (("home", home_id), ("away", away_id)):
        stats = by_team.get(str(team_id))
        if stats is None:
            return None
        sides[side] = {key: _num(stats.get(name)) for name, key in TEAM_KEYS.items()}
    return sides


def _lineup_people(lineups: Optional[Dict[str, Any]]) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, str]]:
    """player id -> lineup info, and team id -> coach name, from the lineup feed."""
    people: Dict[str, Dict[str, Any]] = {}
    coaches: Dict[str, str] = {}
    for side in ("homeTeam", "awayTeam"):
        team = (lineups or {}).get(side) or {}
        team_id = str((team.get("team") or {}).get("id") or "")
        coach = next(iter(team.get("coaches") or []), None)
        coach_name = (((coach or {}).get("person") or {}).get("translations") or {}).get("name", {}).get("EN") if coach else None
        if team_id and coach_name:
            coaches[team_id] = coach_name
        for group, started in (("field", True), ("bench", False)):
            for entry in team.get(group) or []:
                person = entry.get("player") or {}
                if not person.get("id"):
                    continue
                people[str(person["id"])] = {
                    "player_name": person.get("internationalName") or person.get("clubShirtName") or "",
                    "team_id": team_id,
                    "position": POSITION_CODES.get(person.get("fieldPosition") or "", "M"),
                    "shirt": entry.get("jerseyNumber"),
                    "age": _num(person.get("age")),
                    "country": person.get("countryCode"),
                    "photo_url": person.get("imageUrl"),
                    "captain": bool(entry.get("isCaptain") or entry.get("captain")),
                    "started": started,
                }
    return people, coaches


def player_entries(raw: List[Dict[str, Any]], lineups: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Per-player rows in the field layout the readers already use (``shooting``, ``passing``, ``general`` ...)."""
    people, coaches = _lineup_people(lineups)
    data = []
    for entry in raw or []:
        pid = str(entry.get("playerId") or "")
        if not pid:
            continue
        s = _stat_map(entry)
        info = people.get(pid, {})
        minutes = _num(s.get("minutes_played_official")) or 0
        data.append({
            "player_id": pid,
            "player_name": info.get("player_name") or "",
            "team_id": str(entry.get("teamId") or info.get("team_id") or ""),
            "position": info.get("position") or "M",
            "shirt": info.get("shirt"),
            "age": info.get("age"),
            "country": info.get("country"),
            "photo_url": info.get("photo_url"),
            "captain": info.get("captain", False),
            "started": bool(info.get("started")) and minutes > 0,
            "played": minutes > 0,
            "minutes_played": minutes,
            "rating": None,
            "shooting": {"goals": _num(s.get("goals")) or 0, "total_shots": _num(s.get("attempts")),
                         "shots_on_target": _num(s.get("attempts_on_target")), "expected_goals": None},
            "passing": {"assists": _num(s.get("assists")) or 0, "total_passes": _num(s.get("passes_attempted")),
                        "accurate_passes": _num(s.get("passes_completed")), "key_passes": _num(s.get("key_passes"))},
            "defending": {"tackles": _num(s.get("tackles")), "tackles_won": _num(s.get("tackles_won")),
                          "clearances": _num(s.get("clearance_completed")), "ball_recoveries": _num(s.get("recovered_ball")),
                          "interceptions": None},
            "general": {"yellow_cards": _num(s.get("yellow_cards")) or 0, "red_cards": _num(s.get("red_cards")) or 0,
                        "fouls": _num(s.get("fouls_committed")), "was_fouled": _num(s.get("fouls_suffered")),
                        "offsides": _num(s.get("offsides")), "touches": _num(s.get("total_ball_touches"))},
            "goalkeeping": {"saves": _num(s.get("saves"))},
            "physical": {"distance_km": _num(s.get("distance_covered")), "top_speed_kmh": _num(s.get("top_speed"))},
        })
    # Players named in the lineup but missing from the statistics feed (an unused substitute, usually).
    listed = {e["player_id"] for e in data}
    for pid, info in people.items():
        if pid not in listed:
            data.append({"player_id": pid, **{k: info[k] for k in ("player_name", "team_id", "position", "shirt", "age", "country", "photo_url", "captain")},
                         "started": False, "played": False, "minutes_played": 0, "rating": None})
    return {"data": data, "coaches": coaches}


def match_totals(team: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Headline totals in the shape of the legacy ``matches`` columns (no xG: the UEFA feeds do not carry it)."""
    home, away = team["home"], team["away"]

    def total(key: str) -> Optional[float]:
        return None if home.get(key) is None or away.get(key) is None else home[key] + away[key]

    yellow, red = total("yellow_cards"), total("red_cards")
    return {
        "home_won_corners": home.get("corners"), "away_won_corners": away.get("corners"), "total_corners": total("corners"),
        "home_total_throws": home.get("throw_ins"), "away_total_throws": away.get("throw_ins"), "total_throws": total("throw_ins"),
        "total_shots": total("shots"), "total_shots_ontarget": total("shots_on_target"), "total_saves": total("saves"),
        "home_total_yel_card": home.get("yellow_cards"), "away_total_yel_card": away.get("yellow_cards"), "total_yellow_cards": yellow,
        "home_total_red_card": home.get("red_cards"), "away_total_red_card": away.get("red_cards"), "total_red_cards": red,
        "total_cards": None if yellow is None or red is None else yellow + red,
        "total_fouls": total("fouls"),
    }


def _get(session: requests.Session, url: str) -> Optional[Any]:
    resp = session.get(url, timeout=30)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


def fetch_match(session: requests.Session, match_id: int, home_id: int, away_id: int) -> Dict[str, Optional[Dict[str, Any]]]:
    """Both compact payloads of one match; a payload is None when UEFA has not published it (yet)."""
    team_raw = _get(session, f"{MATCHSTATS_API}/team-statistics/{match_id}")
    player_raw = _get(session, f"{MATCHSTATS_API}/player-statistics/{match_id}")
    lineups = _get(session, f"{UEFA_MATCH_API}/{match_id}/lineups")
    team = compact_team_stats(team_raw, home_id, away_id) if team_raw else None
    players = player_entries(player_raw, lineups) if player_raw else None
    if players is not None and not any(p.get("played") for p in players["data"]):
        players = None
    return {"team_stats": team, "player_stats": players}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def store_match(conn: sqlite3.Connection, comp_key: str, match_id: int, payloads: Dict[str, Optional[Dict[str, Any]]]) -> int:
    stored = 0
    for kind, payload in payloads.items():
        if payload is None:
            continue
        from src.db.database import encode_payload

        write_json(match_payload_path(comp_key, "uefa", match_id, kind), payload)
        conn.execute(
            "INSERT OR REPLACE INTO external_match_payloads (match_id, provider, kind, provider_match_id, payload, fetched_at_utc) VALUES (?,?,?,?,?,?)",
            (match_id, PROVIDER, kind, str(match_id), encode_payload(payload), _now()),
        )
        stored += 1
    team = payloads.get("team_stats")
    if team:
        totals = {k: v for k, v in match_totals(team).items() if v is not None}
        if totals:
            conn.execute(f"UPDATE matches SET {', '.join(f'{c} = ?' for c in totals)} WHERE match_id = ?", (*totals.values(), match_id))
    return stored


def sync_match_stats(
    conn: sqlite3.Connection,
    comp_key: str,
    comp_id: int,
    season: str,
    refresh: bool = False,
    limit: Optional[int] = None,
    workers: int = 4,
    session: Optional[requests.Session] = None,
    stored_matches: Optional[List[str]] = None,
) -> Dict[str, int]:
    """Fetch the statistics of every finished match of the season that does not have both payloads yet."""
    rows = [dict(r) for r in conn.execute(
        "SELECT match_id, home_id, home_name, home_score, away_id, away_name, away_score FROM matches "
        "WHERE competition_id = ? AND season = ? AND home_score IS NOT NULL AND away_score IS NOT NULL ORDER BY match_date, match_id",
        (comp_id, season),
    )]
    have: Dict[int, set] = {}
    for r in conn.execute(
        "SELECT p.match_id, p.kind FROM external_match_payloads p JOIN matches m ON m.match_id = p.match_id "
        "WHERE m.competition_id = ? AND m.season = ? AND p.provider = ?",
        (comp_id, season, PROVIDER),
    ):
        have.setdefault(int(r[0]), set()).add(r[1])
    wanted = [r for r in rows if refresh or not set(KINDS) <= have.get(int(r["match_id"]), set())]
    if limit is not None:
        wanted = wanted[:limit]
    counts = {"finished": len(rows), "wanted": len(wanted), "stored": 0, "unpublished": 0}
    session = session or build_session()
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(fetch_match, session, int(r["match_id"]), int(r["home_id"]), int(r["away_id"])): r for r in wanted}
        for future in as_completed(futures):
            row = futures[future]
            payloads = future.result()
            if store_match(conn, comp_key, int(row["match_id"]), payloads):
                conn.commit()
            if payloads.get("player_stats") is None:
                counts["unpublished"] += 1
                continue
            counts["stored"] += 1
            if stored_matches is not None:
                stored_matches.append(f"{row['home_name']} {int(row['home_score'])} - {int(row['away_score'])} {row['away_name']}")
    logger.info("UEFA match stats %s %s: %s", comp_key, season, counts)
    return counts


def missing_player_stats(conn: sqlite3.Connection, comp_id: int, season: str) -> int:
    """Finished matches of the season that still have no stored UEFA player statistics."""
    return conn.execute(
        "SELECT COUNT(*) FROM matches m WHERE m.competition_id = ? AND m.season = ? AND m.home_score IS NOT NULL "
        "AND NOT EXISTS (SELECT 1 FROM external_match_payloads p WHERE p.match_id = m.match_id AND p.provider = ? AND p.kind = 'player_stats')",
        (comp_id, season, PROVIDER),
    ).fetchone()[0]


def main() -> None:
    from src.competitions.registry import get_competition
    from src.config import configure_logging
    from src.db.database import ensure_external_payload_tables, get_db, init_db

    configure_logging()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--competition", required=True, choices=["champions_league", "europa_league"])
    parser.add_argument("--season", default="2026_27", help="season label such as 2026_27, or 'all' for every stored season")
    parser.add_argument("--refresh", action="store_true", help="re-fetch matches that already have both payloads")
    parser.add_argument("--limit", type=int, default=None, help="stop after this many matches per season (for trials)")
    parser.add_argument("--workers", type=int, default=4, help="matches fetched at the same time")
    args = parser.parse_args()

    comp = get_competition(args.competition)
    init_db()
    conn = get_db()
    try:
        ensure_external_payload_tables(conn)
        seasons = [args.season] if args.season != "all" else [
            r[0] for r in conn.execute("SELECT DISTINCT season FROM matches WHERE competition_id = ? ORDER BY season", (comp.id,))
        ]
        for season in seasons:
            counts = sync_match_stats(conn, comp.key, comp.id, season, args.refresh, args.limit, args.workers)
            print(f"{comp.key} {season}: {counts}", flush=True)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
