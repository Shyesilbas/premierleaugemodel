"""Player search, profile, market value and rating routes."""

import json
import logging
from contextlib import closing
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, HTTPException

from src.analytics.player_ratings import get_match_bookings_map, log_match_rating
from src.api import state
from src.api.competition_squads import _finalize_compare_bucket, _new_compare_bucket
from src.config import DB_PATH, DEFAULT_SEASON, PROCESSED_DIR, SEASON_ORDER, SEASONS
from src.db.database import get_db

router = APIRouter()
logger = logging.getLogger("api_server")


def _lookup_tm_player_by_name(conn: Any, player_name: str) -> Any:
    """Resolve a Transfermarkt player row, preferring an exact name match over a surname fallback."""
    clean_name = (player_name or "").strip()
    if not clean_name:
        return None
    last_name = clean_name.split()[-1]
    return conn.execute(
        """
        SELECT * FROM player_market_values
        WHERE competition_id = 39 AND (LOWER(name) = LOWER(?) OR LOWER(name) LIKE LOWER(?))
        ORDER BY (LOWER(name) = LOWER(?)) DESC, market_value DESC
        LIMIT 1
        """,
        (clean_name, f"%{last_name}%", clean_name),
    ).fetchone()

@router.get("/api/players")
def get_players(team_id: Optional[int] = None, search: Optional[str] = None, season: Optional[str] = None, competition: Optional[str] = None, limit: int = 100):
    """Returns player directory with optional filters including season-accurate club rosters."""
    from src.competitions.registry import get_competition
    comp = get_competition(competition) if competition else None
    comp_id = comp.id if comp else 39

    if comp_id != 39:
        from src.api.competition_squads import list_squad_players
        conn = get_db()
        try:
            return list_squad_players(conn, comp_id, season if season and season != "all" else comp.default_season, team_id, search, limit)
        finally:
            conn.close()

    result = state.all_players
    if season and season != "all":
        s_map = state.get_season_players_map(season)
        updated_result = []
        for p in result:
            pid = p.get("id")
            if pid in s_map:
                p_copy = dict(p)
                p_copy["teamId"] = s_map[pid]["teamId"]
                if s_map[pid]["teamName"]:
                    p_copy["teamName"] = s_map[pid]["teamName"]
                updated_result.append(p_copy)
        result = updated_result

    if team_id:
        result = [p for p in result if p.get("teamId") == team_id]
    if search:
        s = search.lower()
        result = [p for p in result if s in p.get("name", "").lower() or s in p.get("teamName", "").lower()]

    return {"players": result[:limit], "total": len(result)}


def _add_opta_log(bucket: Dict[str, Any], opta: Dict[str, Any], minutes: int) -> None:
    """Sum one match's Opta player stats into a compare bucket (kept apart: they cover only recent matches)."""
    acc = bucket.setdefault("opta", {"matches": 0, "minutes": 0, "sums": {}})
    acc["matches"] += 1
    acc["minutes"] += int(opta.get("mins_played") or minutes or 0)
    for key, value in opta.items():
        if key != "mins_played" and isinstance(value, (int, float)):
            acc["sums"][key] = acc["sums"].get(key, 0) + value


def _opta_compare_metrics(bucket: Dict[str, Any]) -> Dict[str, Any]:
    """Opta compare metrics: per-90 rates and success percentages over the matches that have Opta stats.

    Every key is ``None`` when the player has under 45 Opta minutes (or none), so the compare page hides it.
    ``opta_matches`` / ``opta_minutes`` say how many matches the rates rest on.
    """
    acc = bucket.get("opta") or {"matches": 0, "minutes": 0, "sums": {}}
    sums, mins = acc["sums"], acc["minutes"]
    enough = mins >= 45

    def per90(*keys: str) -> Optional[float]:
        return round(sum(sums.get(k, 0) for k in keys) * 90.0 / mins, 2) if enough else None

    def pct(won: str, *total_keys: str) -> Optional[float]:
        total = sum(sums.get(k, 0) for k in total_keys)
        return round(sums.get(won, 0) * 100.0 / total, 1) if enough and total > 0 else None

    return {
        "opta_matches": acc["matches"],
        "opta_minutes": mins,
        "opta_tackles_won_per_90": per90("won_tackle"),
        "opta_tackle_success_pct": pct("won_tackle", "total_tackle"),
        "opta_interceptions_per_90": per90("interception"),
        "opta_recoveries_per_90": per90("ball_recovery"),
        "opta_clearances_per_90": per90("total_clearance"),
        "opta_blocks_per_90": per90("outfielder_block"),
        "opta_dribbled_past_per_90": per90("challenge_lost"),
        "opta_duel_win_pct": pct("duel_won", "duel_won", "duel_lost"),
        "opta_aerial_win_pct": pct("aerial_won", "aerial_won", "aerial_lost"),
        "opta_pass_accuracy": pct("accurate_pass", "total_pass"),
        "opta_passes_per_90": per90("total_pass"),
        "opta_final_third_passes_per_90": per90("successful_final_third_passes"),
        "opta_long_ball_accuracy": pct("accurate_long_balls", "total_long_balls"),
        "opta_cross_accuracy": pct("accurate_cross", "total_cross"),
        "opta_progressive_carries_per_90": per90("progressive_carries"),
        "opta_chances_created_per_90": per90("total_att_assist"),
        "opta_big_chances_created": sums.get("big_chance_created", 0) if enough else None,
        "opta_big_chances_missed": sums.get("big_chance_missed", 0) if enough else None,
        "opta_dribble_success_pct": pct("won_contest", "total_contest"),
        "opta_dribbles_per_90": per90("won_contest"),
        "opta_box_touches_per_90": per90("touches_in_opp_box"),
        "opta_touches_per_90": per90("touches"),
        "opta_possession_lost_per_90": per90("poss_lost_all"),
        "opta_errors": (sums.get("error_lead_to_shot", 0) + sums.get("error_lead_to_goal", 0)) if enough else None,
        "opta_saves_in_box_per_90": per90("saved_ibox"),
        "opta_big_chance_saves": sums.get("big_chance_saves", 0) if enough else None,
        "opta_high_claims_per_90": per90("good_high_claim"),
        "opta_sweeper_actions_per_90": per90("accurate_keeper_sweeper"),
    }


def _build_pl_compare_data() -> Dict[str, Any]:
    """Aggregate Premier League player profiles and per-season stats from cached runtime data."""
    if state._player_logs_dict is None and state.players_logs_file.exists():
        state.get_player_match_logs(0)
    logs_map = state._player_logs_dict or {}
    cards_dict = state.get_player_cards_dict()
    bookings_map = get_match_bookings_map()

    mv_by_name: Dict[str, Dict[str, float]] = {}
    mv_latest_by_name: Dict[str, float] = {}
    mv_by_surname: Dict[str, float] = {}
    with closing(get_db()) as conn:
        rows = conn.execute(
            "SELECT LOWER(TRIM(name)) AS lname, season, market_value_eur "
            "FROM player_market_values WHERE competition_id = 39 ORDER BY season ASC"
        ).fetchall()
        for r in rows:
            lname = r["lname"]
            mv_eur = r["market_value_eur"]
            if not lname or mv_eur is None:
                continue
            val = float(mv_eur)
            mv_by_name.setdefault(lname, {})[r["season"]] = val
            mv_latest_by_name[lname] = val
            parts = lname.split()
            if len(parts) > 1:
                mv_by_surname.setdefault(parts[-1], val)

    def _mv_for(name: str, season_key: str) -> Optional[float]:
        lname = (name or "").lower().strip()
        if not lname:
            return None
        if season_key != "all" and season_key in mv_by_name.get(lname, {}):
            return mv_by_name[lname][season_key]
        if lname in mv_latest_by_name:
            return mv_latest_by_name[lname]
        parts = lname.split()
        return mv_by_surname.get(parts[-1]) if parts else None

    seasons_seen = set(SEASONS)
    averages: Dict[str, Dict[str, Any]] = {}
    # Pre-index per-match goalkeeper saves & goal-kick accuracy + match->season map from matches_summary_all.
    gk_match_stats: Dict[int, Dict[str, float]] = {}
    match_season_map: Dict[int, str] = {}
    if state.df_matches is not None and not state.df_matches.empty:
        dfm = state.df_matches
        cols = set(dfm.columns)
        has_season = "season" in cols
        has_saves = "home_saves" in cols and "away_saves" in cols
        has_gk_pass = (
            "home_accurate_goal_kicks" in cols
            and "home_goal_kicks" in cols
            and "away_accurate_goal_kicks" in cols
            and "away_goal_kicks" in cols
        )
        for row in dfm.itertuples(index=False):
            mid_val = getattr(row, "match_id", None)
            if mid_val is None:
                continue
            mid_int = int(mid_val)
            if has_season:
                sval = getattr(row, "season", None)
                if sval:
                    match_season_map[mid_int] = str(sval)
            if not (has_saves or has_gk_pass):
                continue
            entry: Dict[str, float] = {}
            if has_saves:
                hs = getattr(row, "home_saves", None)
                aws = getattr(row, "away_saves", None)
                if hs == hs and hs is not None:
                    entry["home_saves"] = float(hs)
                if aws == aws and aws is not None:
                    entry["away_saves"] = float(aws)
            if has_gk_pass:
                ha = getattr(row, "home_accurate_goal_kicks", None)
                ht = getattr(row, "home_goal_kicks", None)
                aa = getattr(row, "away_accurate_goal_kicks", None)
                at = getattr(row, "away_goal_kicks", None)
                if ha == ha and ht == ht and ha is not None and ht is not None and float(ht) > 0:
                    entry["home_gk_acc"] = float(ha)
                    entry["home_gk_tot"] = float(ht)
                if aa == aa and at == at and aa is not None and at is not None and float(at) > 0:
                    entry["away_gk_acc"] = float(aa)
                    entry["away_gk_tot"] = float(at)
            if entry:
                gk_match_stats[mid_int] = entry

    # Aggregate per-player shots and shots on target from shots_events_all.parquet (same rules as matches.py).
    player_shots: Dict[Tuple[str, str], List[int]] = {}
    shots_path = PROCESSED_DIR / "shots_events_all.parquet"
    if shots_path.exists() and match_season_map:
        try:
            import pandas as pd

            sdf = pd.read_parquet(shots_path, columns=["match_id", "event_type", "player_ids"])
            shot_types = {"goal", "attempt saved", "miss", "attempt blocked"}
            sot_types = {"goal", "attempt saved"}
            sdf = sdf[sdf["event_type"].isin(shot_types)]
            for mid_val, etype, pids_raw in sdf.itertuples(index=False, name=None):
                if mid_val is None or not pids_raw:
                    continue
                skey = match_season_map.get(int(mid_val))
                if not skey:
                    continue
                try:
                    pids = json.loads(pids_raw) if isinstance(pids_raw, str) else pids_raw
                except (ValueError, TypeError):
                    continue
                if not pids:
                    continue
                shooter = str(int(pids[0]))
                is_sot = 1 if etype in sot_types else 0
                for key in ((skey, shooter), ("all", shooter)):
                    pair = player_shots.get(key)
                    if pair is None:
                        player_shots[key] = [1, is_sot]
                    else:
                        pair[0] += 1
                        pair[1] += is_sot
        except Exception as exc:
            logger.warning("Could not aggregate PL player shots from %s: %s", shots_path, exc)

    profiles: List[Dict[str, Any]] = []

    for player in state.all_players:
        pid = player.get("id")
        if pid is None:
            continue
        pid_str = str(pid)
        p_name = (
            player.get("name")
            or f"{player.get('firstName', '')} {player.get('lastName', '')}".strip()
        )
        pos = player.get("position") or "M"
        raw_logs = logs_map.get(pid_str, logs_map.get(pid, []))

        sorted_logs = sorted(
            raw_logs,
            key=lambda x: (SEASON_ORDER.get(x.get("season", ""), 0), float(x.get("gameweek") or 0)),
        )
        buckets: Dict[str, Dict[str, Any]] = {}
        for m in sorted_logs:
            m_season = m.get("season")
            if not m_season:
                continue
            seasons_seen.add(m_season)
            mins = int(m.get("minutes_played") or 0)
            goals = int(m.get("goals") or 0)
            assists = int(m.get("assists") or 0)
            t_score = m.get("team_score")
            o_score = m.get("opp_score")
            tid = m.get("team_id")
            tname = m.get("team_name")
            rating = log_match_rating(m, pos, bookings_map, int(pid))

            is_gk = str(pos).upper() in ("G", "GK", "GOALKEEPER")
            m_mid = m.get("match_id")
            gk_row = gk_match_stats.get(int(m_mid)) if (is_gk and m_mid is not None and mins >= 60) else None
            side_prefix = "home" if m.get("is_home") else "away"

            for bkey in (m_season, "all"):
                b = buckets.setdefault(bkey, _new_compare_bucket(False))
                b["appearances"] += 1
                if m.get("started"):
                    b["starts"] += 1
                b["minutes"] += mins
                b["goals"] += goals
                b["assists"] += assists
                if o_score is not None and float(o_score) == 0.0 and mins >= 60:
                    b["clean_sheets"] += 1
                if o_score is not None and mins > 0:
                    b["goals_conceded"] += int(float(o_score))
                if m.get("opta"):
                    _add_opta_log(b, m["opta"], mins)
                if gk_row is not None:
                    sv = gk_row.get(f"{side_prefix}_saves")
                    if sv is not None:
                        b["saves"] = (b.get("saves") or 0) + int(round(sv))
                    gka = gk_row.get(f"{side_prefix}_gk_acc")
                    gkt = gk_row.get(f"{side_prefix}_gk_tot")
                    if gka is not None and gkt is not None:
                        b["accurate_passes"] = (b.get("accurate_passes") or 0) + int(round(gka))
                        b["total_passes"] = (b.get("total_passes") or 0) + int(round(gkt))
                if t_score is not None and o_score is not None and float(t_score) > float(o_score):
                    b["wins"] += 1
                if rating is not None:
                    b["ratings"].append(float(rating))
                if tid is not None and tid not in b["teams"]:
                    b["teams"].append(tid)
                if tname and tname not in b["team_names"]:
                    b["team_names"].append(tname)

        if not buckets:
            continue

        all_y, all_r = 0, 0
        for skey, b in buckets.items():
            if skey == "all":
                continue
            cinfo = cards_dict.get(f"{skey}_{pid_str}", {})
            y = int(cinfo.get("yellow", 0))
            r = int(cinfo.get("red", 0))
            b["yellow"] = y
            b["red"] = r
            all_y += y
            all_r += r
        if "all" in buckets:
            buckets["all"]["yellow"] = all_y
            buckets["all"]["red"] = all_r

        p_avgs: Dict[str, Any] = {}
        for skey, b in buckets.items():
            if player_shots:
                sh = player_shots.get((skey, pid_str))
                b["shots"] = sh[0] if sh else 0
                b["shots_on_target"] = sh[1] if sh else 0
            p_avgs[skey] = {**_finalize_compare_bucket(b, _mv_for(p_name, skey)), **_opta_compare_metrics(b)}
        averages[pid_str] = p_avgs

        latest_team_id = buckets["all"]["teams"][-1] if buckets.get("all", {}).get("teams") else player.get("teamId")
        latest_team_name = (
            buckets["all"]["team_names"][-1]
            if buckets.get("all", {}).get("team_names")
            else (player.get("teamName") or "")
        )
        mv_eur = _mv_for(p_name, DEFAULT_SEASON)
        profiles.append({
            "id": pid,
            "name": p_name,
            "position": pos,
            "teamId": latest_team_id,
            "teamName": latest_team_name,
            "teamBadge": f"/badges/{latest_team_id}.svg" if latest_team_id else None,
            "shirt": player.get("shirt"),
            "country": player.get("country"),
            "age": None,
            "photo_url": state.resolve_player_photo(pid, player),
            "market_value_eur": mv_eur,
            "market_value_formatted": _format_player_mv(mv_eur) if mv_eur is not None else None,
        })

    def _pl_sort_key(p: Dict[str, Any]) -> Tuple[int, float, int, int, str]:
        p_avgs = averages.get(str(p["id"]), {})
        active = 1 if DEFAULT_SEASON in p_avgs else 0
        mv = float(p.get("market_value_eur") or 0.0)
        cur = p_avgs.get(DEFAULT_SEASON) or p_avgs.get("all") or {}
        return (-active, -mv, -int(cur.get("goals_plus_assists", 0)), -int(cur.get("appearances", 0)), p["name"])

    profiles.sort(key=_pl_sort_key)
    ordered_seasons = sorted(
        [s for s in seasons_seen if s in SEASON_ORDER],
        key=lambda s: SEASON_ORDER[s],
        reverse=True,
    )
    return {
        "competition": "premier_league",
        "seasons": ordered_seasons + ["all"],
        "profiles": profiles,
        "averages": averages,
    }


@router.get("/api/players/compare-data")
def get_players_compare_data(competition: Optional[str] = None):
    """Return pre-aggregated player directory profiles and per-season statistics for fast comparison."""
    from src.competitions.registry import get_competition

    try:
        comp = get_competition(competition) if competition else get_competition("premier_league")
    except KeyError:
        raise HTTPException(status_code=400, detail="Unknown competition")

    db_mtime = DB_PATH.stat().st_mtime_ns if DB_PATH.exists() else 0
    cache_key = (comp.key, state._loaded_data_version, db_mtime)
    cached = state._player_compare_cache.get(cache_key)
    if cached is not None:
        return cached

    if comp.id != 39:
        from src.api.competition_squads import build_compare_data

        with closing(get_db()) as conn:
            result = build_compare_data(conn, comp.id, comp.key, comp.default_season)
    else:
        result = _build_pl_compare_data()

    # Keep only fresh cache entries per competition
    stale_keys = [k for k in state._player_compare_cache if k[0] == comp.key]
    for k in stale_keys:
        state._player_compare_cache.pop(k, None)
    state._player_compare_cache[cache_key] = result
    return result


@router.get("/api/players/profile")
def get_player_profile(player_id: str, season: Optional[str] = "all", competition: Optional[str] = None):
    """
    Returns player profile and their match-by-match preview log:
    including opponent, score, minutes played, goals, and assists.
    """
    from src.competitions.registry import get_competition
    comp = get_competition(competition) if competition else None
    if comp and comp.id != 39:
        from src.api.competition_squads import build_player_profile
        conn = get_db()
        try:
            profile = build_player_profile(conn, comp.id, season if season and season != "all" else comp.default_season, player_id)
            if profile is not None and comp.is_domestic:
                # A national league's player also appears in Europe: his UCL / UEL games, matched by name inside his club.
                from src.api.european_fixtures import competition_label, player_european_log
                for match in profile["matches"]:
                    match["competition"] = competition_label(comp.id)
                club = profile["player"].get("teamName")
                profile["european"] = player_european_log(conn, profile["player"].get("name") or "", {profile["season"]: {club}} if club else {})
        finally:
            conn.close()
        if profile is None:
            raise HTTPException(status_code=404, detail="Player not found in this competition")
        return profile

    player = next((p for p in state.all_players if str(p.get("id")) == str(player_id)), None)
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")

    raw_logs = state.get_player_match_logs(player_id)
    if season and season != "all":
        logs = [m for m in raw_logs if m.get("season") == season]
    else:
        logs = raw_logs

    # Clone player dict and ensure teamId, teamName, and photo_url are current
    player_data = dict(player)
    player_data["photo_url"] = state.resolve_player_photo(player_id, player_data)
    active_logs = logs if logs else raw_logs
    if active_logs:
        sorted_active = sorted(
            active_logs, 
            key=lambda x: (SEASON_ORDER.get(x.get("season", ""), 0), float(x.get("gameweek") or 0))
        )
        latest_match = sorted_active[-1]
        if latest_match.get("team_id"):
            player_data["teamId"] = latest_match["team_id"]
    # Fetch authentic Transfermarkt player market value
    tm_mv = None
    p_name = player_data.get("name") or f"{player_data.get('firstName', '')} {player_data.get('lastName', '')}".strip()
    try:
        with closing(get_db()) as conn:
            row = _lookup_tm_player_by_name(conn, p_name)
            if row:
                mv_eur = row["market_value_eur"]
                tm_mv = {
                    "tm_id": row["player_id"],
                    "market_value_eur": mv_eur,
                    "formatted": f"€{mv_eur:,.1f}M" if mv_eur >= 1.0 else f"€{int(mv_eur*1000)}k"
                }
    except Exception as e:
        logger.warning(f"Error fetching player market value: {e}")

    player_data["market_value"] = tm_mv

    tot_mins = sum(m.get("minutes_played", 0) for m in logs)
    tot_goals = sum(m.get("goals", 0) for m in logs)
    tot_assists = sum(m.get("assists", 0) for m in logs)

    bookings_map = get_match_bookings_map()
    pos = player.get("position") or "M"

    enriched_matches = []
    valid_ratings = []
    for m in logs:
        m_copy = dict(m)
        m_rating = log_match_rating(m_copy, pos, bookings_map, player_id)
        m_copy["rating"] = m_rating
        if m_rating is not None:
            valid_ratings.append(m_rating)
        enriched_matches.append(m_copy)

    avg_rating = round(sum(valid_ratings) / len(valid_ratings), 1) if valid_ratings else None

    # Champions League / Europa League games, matched by name inside the clubs he played for that season.
    from src.api.european_fixtures import player_european_log
    clubs_by_season: Dict[str, set] = {}
    for m in logs:
        if m.get("season") and m.get("team_name"):
            clubs_by_season.setdefault(m["season"], set()).add(m["team_name"])
    conn = get_db()
    try:
        european = player_european_log(conn, p_name, clubs_by_season)
    finally:
        conn.close()

    return {
        "european": european,
        "player": player_data,
        "season": season,
        "season_stats": {
            "appearances": len(logs),
            "minutes": tot_mins,
            "goals": tot_goals,
            "assists": tot_assists,
            "average_rating": avg_rating,
            "rated_matches_count": len(valid_ratings),
        },
        "matches": enriched_matches,
    }


TR_MONTHS = {
    '01': 'Oca', '02': 'Şub', '03': 'Mar', '04': 'Nis', '05': 'May', '06': 'Haz',
    '07': 'Tem', '08': 'Ağu', '09': 'Eyl', '10': 'Eki', '11': 'Kas', '12': 'Ara'
}


def _format_date_tr(iso_date: str) -> str:
    try:
        parts = iso_date.split('-')
        return f"{int(parts[2])} {TR_MONTHS.get(parts[1], parts[1])} {parts[0]}"
    except Exception:
        return iso_date


def _format_player_mv(mv_eur: Optional[float]) -> str:
    if mv_eur is None:
        return "—"
    if mv_eur >= 1000.0:
        return f"€{mv_eur/1000:.2f}B"
    if mv_eur >= 1.0:
        return f"€{mv_eur:,.1f}M"
    return f"€{int(mv_eur * 1000)}k"


@router.get("/api/players/{player_id}/market-value-history")
def get_player_market_value_history(player_id: str, name: Optional[str] = None):
    """
    Returns authentic career market value progression curve & chronological history
    for a player, sourced from Transfermarkt career evaluations with SQLite fallback.
    """
    conn = get_db()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS player_market_value_history_cache (
                tm_id TEXT PRIMARY KEY,
                player_name TEXT,
                data_json TEXT,
                updated_at TEXT
            )
        """)
        conn.commit()

        # 1. Resolve Transfermarkt player record
        tm_row = conn.execute(
            "SELECT * FROM player_market_values WHERE player_id = ? ORDER BY season DESC LIMIT 1",
            (str(player_id),)
        ).fetchone()

        if not tm_row and name:
            tm_row = _lookup_tm_player_by_name(conn, name)

        if not tm_row:
            # Check all_players registry by ID
            pl_match = next((p for p in state.all_players if str(p.get("id")) == str(player_id)), None)
            if pl_match:
                pname = pl_match.get("name") or f"{pl_match.get('firstName', '')} {pl_match.get('lastName', '')}".strip()
                tm_row = _lookup_tm_player_by_name(conn, pname)

        tm_id = str(tm_row["player_id"]) if tm_row else (str(player_id) if str(player_id).isdigit() and len(str(player_id)) >= 5 else None)
        resolved_name = tm_row["name"] if tm_row else (name or f"Oyuncu {player_id}")
        resolved_pos = tm_row["position"] if tm_row else None
        resolved_team_id = tm_row["team_id"] if tm_row else None

        # 2. Check SQLite cache
        cached_data = None
        if tm_id:
            c_row = conn.execute(
                "SELECT data_json FROM player_market_value_history_cache WHERE tm_id = ?",
                (tm_id,)
            ).fetchone()
            if c_row and c_row["data_json"]:
                try:
                    cached_data = json.loads(c_row["data_json"])
                except Exception:
                    cached_data = None

        # 3. If not cached, fetch from Transfermarkt API
        if not cached_data and tm_id:
            try:
                import urllib.request

                from src.ingest.fetch_transfermarkt_league import BASE, USER_AGENT, history_record
                # the site's own value graph (the transfermarkt-api.fly.dev mirror allows about one request every 2 s)
                url = f"{BASE}/ceapi/marketValueDevelopment/graph/{tm_id}"
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
                with urllib.request.urlopen(req, timeout=4) as resp:
                    cached_data = history_record(tm_id, json.loads(resp.read().decode()))
                    conn.execute(
                        "INSERT OR REPLACE INTO player_market_value_history_cache (tm_id, player_name, data_json, updated_at) VALUES (?, ?, ?, datetime('now'))",
                        (tm_id, resolved_name, json.dumps(cached_data))
                    )
                    conn.commit()
            except Exception as e:
                logger.warning(f"Could not fetch TM market value for player {tm_id}: {e}")

        # 4. Parse history points
        raw_history = (cached_data or {}).get("marketValueHistory", [])
        history_points = []
        prev_val = None

        if raw_history:
            for item in raw_history:
                mv_raw = item.get("marketValue", 0)
                mv_eur = round(mv_raw / 1_000_000, 2)
                chg_pct = round(((mv_eur - prev_val) / prev_val) * 100, 1) if prev_val and prev_val > 0 else None
                chg_diff = round(mv_eur - prev_val, 2) if prev_val is not None else None
                prev_val = mv_eur
                dt = item.get("date", "")

                history_points.append({
                    "date": dt,
                    "year": dt.split("-")[0] if "-" in dt else "",
                    "date_formatted": _format_date_tr(dt),
                    "age": item.get("age"),
                    "club_name": item.get("clubName") or "Kulüp",
                    "market_value": mv_raw,
                    "market_value_eur": mv_eur,
                    "formatted": _format_player_mv(mv_eur),
                    "change_pct": chg_pct,
                    "change_diff": chg_diff,
                })
        else:
            # Fallback to SQLite seasonal records
            seasonal_rows = conn.execute(
                "SELECT season, market_value, market_value_eur, age FROM player_market_values WHERE player_id = ? OR (competition_id = 39 AND LOWER(name) = LOWER(?)) ORDER BY season ASC",
                (tm_id or "", resolved_name)
            ).fetchall()
            for s_row in seasonal_rows:
                mv_eur = s_row["market_value_eur"]
                chg_pct = round(((mv_eur - prev_val) / prev_val) * 100, 1) if prev_val and prev_val > 0 else None
                chg_diff = round(mv_eur - prev_val, 2) if prev_val is not None else None
                prev_val = mv_eur
                s_label = s_row["season"].replace("_", "/")
                history_points.append({
                    "date": s_row["season"],
                    "year": s_row["season"].split("_")[0],
                    "date_formatted": f"{s_label} Sezonu",
                    "age": s_row["age"],
                    "club_name": "Premier League",
                    "market_value": s_row["market_value"],
                    "market_value_eur": mv_eur,
                    "formatted": _format_player_mv(mv_eur),
                    "change_pct": chg_pct,
                    "change_diff": chg_diff,
                })

        first_point = history_points[0] if history_points else None
        current_point = history_points[-1] if history_points else None
        peak_point = max(history_points, key=lambda x: x["market_value_eur"]) if history_points else None

        total_growth_pct = None
        total_growth_diff = None
        if first_point and current_point and first_point["market_value_eur"] > 0:
            total_growth_pct = round(((current_point["market_value_eur"] - first_point["market_value_eur"]) / first_point["market_value_eur"]) * 100, 1)
            total_growth_diff = round(current_point["market_value_eur"] - first_point["market_value_eur"], 2)

        team_meta = state.teams_dict.get(resolved_team_id, {}) if resolved_team_id else {}
        team_badge = team_meta.get("badge")
        if not team_meta and resolved_team_id:  # a club outside the PL registry: its logo and name from the stored matches
            club = conn.execute(
                "SELECT home_name AS name, home_logo AS logo FROM matches WHERE home_id = ? AND home_logo IS NOT NULL ORDER BY match_date DESC LIMIT 1",
                (resolved_team_id,),
            ).fetchone()
            if club:
                team_meta = {"name": club["name"], "badge": club["logo"]}
                team_badge = club["logo"]
        team_badge = team_badge or (f"/badges/{resolved_team_id}.svg" if resolved_team_id else None)

        return {
            "player_id": player_id,
            "tm_id": tm_id,
            "name": resolved_name,
            "position": resolved_pos,
            "team_id": resolved_team_id,
            "team_name": team_meta.get("name"),
            "team_badge": team_badge,
            "current_value": current_point,
            "peak_value": peak_point,
            "first_value": first_point,
            "total_growth_pct": total_growth_pct,
            "total_growth_diff": total_growth_diff,
            "evaluations_count": len(history_points),
            "history": history_points,
        }
    finally:
        conn.close()
