"""League statistics route: week and season rankings for the Statistics page."""

import json
import logging
import sqlite3
import threading
import unicodedata
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from fastapi import APIRouter, HTTPException, Query

from src.analytics.league_stats import build_league_stats
from src.analytics.player_ratings import get_match_bookings_map
from src.api import state
from src.config import DB_PATH, DEFAULT_SEASON, PROCESSED_DIR, SEASONS
from src.db.database import get_db
from src.ingest.files import atomic_write_json

router = APIRouter()
logger = logging.getLogger("api_server")

GOAL_EVENTS_FILE = PROCESSED_DIR / "shots_events_all.parquet"
STATS_CACHE_PATH = PROCESSED_DIR / ".league_stats_cache.json"
_STATS_CACHE_VERSION = 1
_CACHE_LIMIT = 64

_goal_events_cache: Tuple[int, pd.DataFrame] = (0, pd.DataFrame())
_cache_lock = threading.Lock()
_disk_cache_fingerprint: Optional[Tuple[Any, ...]] = None
_result_cache: Dict[str, Dict[str, Any]] = {}


def _source_files() -> Tuple[Path, ...]:
    return (
        PROCESSED_DIR / "matches_summary_all.parquet",
        GOAL_EVENTS_FILE,
        PROCESSED_DIR / "player_match_logs.json",
        DB_PATH,
    )


def _stats_source_fingerprint() -> Tuple[Any, ...]:
    items: List[Tuple[str, int, int]] = []
    for path in _source_files():
        try:
            st = path.stat()
            items.append((path.name, int(st.st_mtime_ns), int(st.st_size)))
        except OSError:
            items.append((path.name, 0, 0))
    return (state._loaded_data_version, tuple(items))


def _fingerprint_to_json(fp: Tuple[Any, ...]) -> Dict[str, Any]:
    return {
        "data_version": fp[0],
        "files": [list(item) for item in fp[1]],
    }


def _fingerprint_from_json(payload: Any) -> Optional[Tuple[Any, ...]]:
    if not isinstance(payload, dict):
        return None
    files = payload.get("files")
    if not isinstance(files, list):
        return None
    try:
        parsed_files = tuple((str(f[0]), int(f[1]), int(f[2])) for f in files)
    except (IndexError, TypeError, ValueError):
        return None
    return (payload.get("data_version"), parsed_files)


def _cache_key(season: str, scope: str, gameweek: Optional[int]) -> str:
    if scope == "season":
        return f"{season}|season|all"
    gw_part = str(int(gameweek)) if gameweek is not None else "latest"
    return f"{season}|week|{gw_part}"


def _ensure_cache_loaded(current_fp: Tuple[Any, ...]) -> None:
    """Hydrate in-memory cache from disk when the on-disk fingerprint matches current data."""
    global _disk_cache_fingerprint
    if _disk_cache_fingerprint == current_fp:
        return

    _result_cache.clear()
    _disk_cache_fingerprint = current_fp

    if not STATS_CACHE_PATH.exists():
        return
    try:
        raw = json.loads(STATS_CACHE_PATH.read_text(encoding="utf-8"))
        if raw.get("version") != _STATS_CACHE_VERSION:
            return
        disk_fp = _fingerprint_from_json(raw.get("fingerprint"))
        # Match on file stats regardless of process-local data_version (which resets to 0 on restart).
        if disk_fp is None or disk_fp[1] != current_fp[1]:
            return
        entries = raw.get("entries")
        if isinstance(entries, dict):
            for k, v in entries.items():
                if isinstance(k, str) and isinstance(v, dict):
                    _result_cache[k] = v
    except (OSError, ValueError, TypeError):
        return


def _persist_cache_locked(current_fp: Tuple[Any, ...]) -> None:
    try:
        atomic_write_json(
            STATS_CACHE_PATH,
            {
                "version": _STATS_CACHE_VERSION,
                "fingerprint": _fingerprint_to_json(current_fp),
                "entries": _result_cache,
            },
        )
    except OSError as exc:
        logger.warning("Could not persist league stats disk cache: %s", exc)


def clear_league_stats_cache() -> None:
    """Reset in-memory league stats cache (disk cache self-invalidates via fingerprint)."""
    global _disk_cache_fingerprint
    with _cache_lock:
        _result_cache.clear()
        _disk_cache_fingerprint = None


def warm_league_stats_cache(season: str = DEFAULT_SEASON) -> None:
    """Pre-compute and persist default week and season stats payloads for fast cold loads."""
    if season not in SEASONS:
        return
    for scope in ("week", "season"):
        get_league_stats(season=season, scope=scope, gameweek=None, competition=None)


def _goal_events() -> pd.DataFrame:
    """Goal rows of the shot-event file, reloaded when the file changes."""
    global _goal_events_cache
    if not GOAL_EVENTS_FILE.exists():
        return pd.DataFrame()
    mtime = GOAL_EVENTS_FILE.stat().st_mtime_ns
    if _goal_events_cache[0] != mtime:
        events = pd.read_parquet(GOAL_EVENTS_FILE, columns=["match_id", "event_id", "event_type", "minute", "seconds", "text"])
        _goal_events_cache = (mtime, events[events["event_type"] == "goal"].reset_index(drop=True))
    return _goal_events_cache[1]


def _audit_rows(season: str) -> List[Dict[str, Any]]:
    try:
        with closing(get_db()) as conn:
            cursor = conn.execute(
                "SELECT match_id, actual_result, prob_home, prob_draw, prob_away FROM model_match_audit WHERE season = ?",
                (season,),
            )
            return [dict(row) for row in cursor.fetchall()]
    except sqlite3.Error:
        logger.warning("model_match_audit is unavailable; the surprises section stays empty")
        return []


def _normalise(name: Any) -> str:
    """Lower-case, accent-free name used to join Transfermarkt rows to the PL player registry."""
    decomposed = unicodedata.normalize("NFKD", str(name or ""))
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower().strip()


def _ages(season: str) -> Dict[int, int]:
    """Player age by registry id; Transfermarkt ids differ from PL ids, so rows join on name."""
    try:
        with closing(get_db()) as conn:
            rows = conn.execute(
                "SELECT team_id, name, age FROM player_market_values WHERE season = ? AND age IS NOT NULL AND competition_id = 39",
                (season,),
            ).fetchall()
    except sqlite3.Error:
        return {}

    by_team_name: Dict[Tuple[int, str], int] = {}
    by_name: Dict[str, List[int]] = {}
    by_team_last: Dict[Tuple[int, str], List[int]] = {}
    for row in rows:
        full = _normalise(row["name"])
        by_team_name[(int(row["team_id"]), full)] = int(row["age"])
        by_name.setdefault(full, []).append(int(row["age"]))
        by_team_last.setdefault((int(row["team_id"]), full.split(" ")[-1]), []).append(int(row["age"]))

    ages: Dict[int, int] = {}
    for pid, reg in state.player_registry_map.items():
        full = _normalise(reg.get("name"))
        team_id = int(reg["teamId"]) if reg.get("teamId") is not None else -1
        found = by_team_name.get((team_id, full))
        if found is None and len(by_name.get(full, [])) == 1:
            found = by_name[full][0]
        if found is None:
            last_matches = by_team_last.get((team_id, full.split(" ")[-1]), [])
            found = last_matches[0] if len(last_matches) == 1 else None
        if found is not None:
            ages[pid] = found
    return ages


def _player_logs() -> Dict[str, List[Dict[str, Any]]]:
    state.get_player_match_logs(0)  # loads the lazily cached dict
    return state._player_logs_dict or {}


@router.get("/api/stats")
def get_league_stats(
    season: str = Query(DEFAULT_SEASON),
    scope: str = Query("week", pattern="^(week|season)$"),
    gameweek: Optional[int] = Query(None, ge=1, le=38),
    competition: Optional[str] = Query(None),
):
    """Rankings for one gameweek (scope=week) or the whole season (scope=season).

    Scope sections cover only the selected scope; cumulative sections (goalkeepers, minutes,
    young players, referees, form, movers, venue tables, goal minutes) cover everything up to
    and including the selected gameweek.
    """
    from src.competitions.registry import get_competition
    comp = get_competition(competition) if competition else None
    comp_id = comp.id if comp else 39

    if comp_id != 39:
        from src.api.competition_stats import build_competition_stats
        from src.db.database import get_db
        conn = get_db()
        try:
            return build_competition_stats(conn, comp_id, season, scope, gameweek)
        finally:
            conn.close()

    if season not in SEASONS:
        raise HTTPException(status_code=404, detail=f"Unknown season: {season}")

    fp = _stats_source_fingerprint()
    key = _cache_key(season, scope, gameweek)
    with _cache_lock:
        _ensure_cache_loaded(fp)
        cached = _result_cache.get(key)
        if cached is not None:
            return cached

    result = build_league_stats(
        season=season,
        scope=scope,
        gameweek=gameweek,
        matches=state.df_matches,
        logs=_player_logs(),
        registry=state.player_registry_map,
        bookings=get_match_bookings_map(),
        goal_events=_goal_events(),
        audit_rows=_audit_rows(season),
        ages=_ages(season),
        teams=state.teams_dict,
        photo_url=state.resolve_player_photo,
    )

    with _cache_lock:
        _ensure_cache_loaded(fp)
        if len(_result_cache) >= _CACHE_LIMIT:
            oldest_key = next(iter(_result_cache))
            _result_cache.pop(oldest_key, None)
        _result_cache[key] = result
        # Also alias resolved gameweek so selecting the latest completed week explicitly is an instant hit.
        resolved_gw = result.get("gameweek")
        if scope == "week" and gameweek is None and resolved_gw is not None:
            _result_cache[_cache_key(season, "week", int(resolved_gw))] = result
        _persist_cache_locked(fp)
    return result
