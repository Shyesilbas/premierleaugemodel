#!/usr/bin/env python3
"""
Dynamic Player Rating & Lineup Impact Engine
Computes 0-10 player performance ratings (Overall, Attack, Defense, Cards Risk)
using 70% Recent Form (EWMA last 5 games) + 30% Season Baseline.
Provides projected & official lineup aggregations and transparent model modulators.
"""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("player_ratings")

from src.config import MATCHES_RAW_DIR, PROCESSED_DIR, DEFAULT_SEASON

# Opta player-stat component of the completed-match rating (PL matches with a ``<match>_playerstats`` file).
# Weighted actions the event feeds cannot see: defending, duels, ball security, progression, chance quality
# and goalkeeping. Passes count through ``OPTA_INACCURATE_PASS_WEIGHT`` per missed pass.
OPTA_COMPONENT_WEIGHTS: Dict[str, float] = {
    "won_tackle": 0.12,
    "interception": 0.10,
    "ball_recovery": 0.04,
    "total_clearance": 0.03,
    "outfielder_block": 0.10,
    "offside_provoked": 0.04,
    "aerial_won": 0.05,
    "aerial_lost": -0.03,
    "challenge_lost": -0.06,
    "won_contest": 0.08,
    "dispossessed": -0.06,
    "progressive_carries": 0.03,
    "successful_final_third_passes": 0.015,
    "big_chance_created": 0.25,
    "big_chance_missed": -0.30,
    "error_lead_to_shot": -0.40,
    "error_lead_to_goal": -1.00,
    "saved_ibox": 0.10,
    "big_chance_saves": 0.30,
    "good_high_claim": 0.08,
    "punches": 0.03,
    "accurate_keeper_sweeper": 0.08,
}
OPTA_INACCURATE_PASS_WEIGHT = -0.02
# Mean weighted component per 90 minutes by position, measured on the last 40 finished PL matches before
# 5 Dec 2026 (1,243 player-matches, >= 30 minutes). Subtracting it keeps the average rating where the
# event-only formula puts it, so matches with and without Opta stats stay on one scale.
OPTA_POSITION_MEAN_PER90: Dict[str, float] = {"G": 0.728, "D": 0.749, "M": 0.659, "F": 0.172}

# Opta fields the match page shows for a player (missing fields are zero: the feed omits zeros).
OPTA_DISPLAY_FIELDS: Tuple[str, ...] = (
    "mins_played", "touches", "total_pass", "accurate_pass", "total_final_third_passes",
    "successful_final_third_passes", "total_long_balls", "accurate_long_balls", "total_cross", "accurate_cross",
    "total_through_ball", "accurate_through_ball", "progressive_carries", "total_att_assist", "big_chance_created",
    "big_chance_missed", "total_contest", "won_contest", "touches_in_opp_box", "total_tackle", "won_tackle",
    "interception", "ball_recovery", "total_clearance", "outfielder_block", "duel_won", "duel_lost", "aerial_won",
    "aerial_lost", "challenge_lost", "poss_lost_all", "dispossessed", "error_lead_to_shot", "error_lead_to_goal",
    "saves", "saved_ibox", "big_chance_saves", "good_high_claim", "punches", "accurate_keeper_sweeper",
    "goals_conceded",
)


def opta_rating_component(opta: Dict[str, Any], pos: str) -> float:
    """Position-centred Opta component: weighted actions minus the position's per-90 mean for the minutes played."""
    weighted = sum(w * float(opta.get(k) or 0) for k, w in OPTA_COMPONENT_WEIGHTS.items())
    missed_passes = max(0.0, float(opta.get("total_pass") or 0) - float(opta.get("accurate_pass") or 0))
    weighted += OPTA_INACCURATE_PASS_WEIGHT * missed_passes
    group = str(pos or "M").upper()[:1]
    mean_per90 = OPTA_POSITION_MEAN_PER90.get(group, OPTA_POSITION_MEAN_PER90["M"])
    mins = float(opta.get("mins_played") or 0)
    return weighted - mean_per90 * mins / 90.0


# Bump when booking parsing changes so the persisted cache (also restored in CI) is rebuilt.
# v2: second-yellow dismissals ("YR") count as a red card instead of a second yellow.
BOOKINGS_CACHE_VERSION = 2

# Match-rating credit per key pass (chance created that did not become a goal).
KEY_PASS_WEIGHT = 0.15

# Global module caches
_bookings_cache: Optional[Dict[int, Dict[int, Dict[str, int]]]] = None
_player_logs_cache: Optional[Dict[str, List[Dict[str, Any]]]] = None
_player_reg_cache: Optional[Dict[int, Dict[str, Any]]] = None


def clear_caches() -> None:
    """Drop module-level player log, registry, and booking caches after dataset reloads."""
    global _bookings_cache, _player_logs_cache, _player_reg_cache
    _bookings_cache = None
    _player_logs_cache = None
    _player_reg_cache = None


def get_match_bookings_map() -> Dict[int, Dict[int, Dict[str, int]]]:
    """
    Returns map: match_id -> player_id -> {'yellow': int, 'red': int}.
    Loaded from cached json or extracted once from raw match details.
    """
    global _bookings_cache
    if _bookings_cache is not None:
        return _bookings_cache

    cache_file = PROCESSED_DIR / "match_player_bookings_cache.json"
    bookings_map: Dict[int, Dict[int, Dict[str, int]]] = {}
    cache_mtime = 0.0
    if cache_file.exists():
        try:
            cache_mtime = cache_file.stat().st_mtime
            with cache_file.open("r", encoding="utf-8") as f:
                raw_data = json.load(f)
            if raw_data.get("__version__") != BOOKINGS_CACHE_VERSION:
                raise ValueError("stale bookings cache version")
            bookings_map = {
                int(mid): {int(pid): b for pid, b in pmap.items()}
                for mid, pmap in raw_data.items()
                if mid != "__version__"
            }
        except Exception as e:
            logger.warning(f"Error reading match_player_bookings_cache.json: {e}")
            bookings_map = {}
            cache_mtime = 0.0

    # Incrementally parse any raw match details newer than the cache (or all files on cold build).
    updated = False
    if MATCHES_RAW_DIR.exists():
        from src.ingest.files import iter_match_files, match_id_from_filename, read_json_file

        for f in iter_match_files(MATCHES_RAW_DIR, "details"):
            try:
                mid = match_id_from_filename(f, "details")
                if cache_mtime > 0.0 and f.stat().st_mtime <= cache_mtime:
                    continue
                d = read_json_file(f)
                b_map: Dict[int, Dict[str, int]] = {}
                for e in d.get("events", []):
                    if e.get("type") == "B":
                        pid = e.get("personId")
                        desc = e.get("description", "Y")
                        if pid:
                            pid_int = int(pid)
                            if pid_int not in b_map:
                                b_map[pid_int] = {"yellow": 0, "red": 0}
                            if desc in ("R", "YR", "Y2R"):
                                b_map[pid_int]["red"] += 1
                            else:
                                b_map[pid_int]["yellow"] += 1
                if b_map:
                    bookings_map[mid] = b_map
                updated = True
            except Exception:
                continue

    _bookings_cache = bookings_map
    if updated or not cache_file.exists():
        try:
            PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
            with cache_file.open("w", encoding="utf-8") as f:
                json.dump({"__version__": BOOKINGS_CACHE_VERSION, **{str(k): v for k, v in bookings_map.items()}}, f)
        except Exception as e:
            logger.warning(f"Could not persist bookings cache: {e}")

    return _bookings_cache


def get_all_player_logs() -> Dict[str, List[Dict[str, Any]]]:
    """Returns player match logs indexed by player ID string."""
    global _player_logs_cache
    if _player_logs_cache is not None:
        return _player_logs_cache
    logs_file = PROCESSED_DIR / "player_match_logs.json"
    if logs_file.exists():
        with logs_file.open("r", encoding="utf-8") as f:
            _player_logs_cache = json.load(f)
    else:
        _player_logs_cache = {}
    return _player_logs_cache


def get_all_players_registry() -> Dict[int, Dict[str, Any]]:
    """Returns players registry indexed by int player ID."""
    global _player_reg_cache
    if _player_reg_cache is not None:
        return _player_reg_cache
    reg_file = PROCESSED_DIR / "players_registry.json"
    if reg_file.exists():
        with reg_file.open("r", encoding="utf-8") as f:
            data = json.load(f)
            _player_reg_cache = {int(p["id"]): p for p in data if "id" in p}
    else:
        _player_reg_cache = {}
    return _player_reg_cache


def calculate_single_match_score(
    log: Dict[str, Any],
    pos: str,
    bookings_map: Dict[int, Dict[int, Dict[str, int]]],
    player_id: int
) -> Optional[Dict[str, float]]:
    """
    Computes a calibrated 0-10 rating for a player in a single match.
    Returns: {'overall': float, 'attack': float, 'defense': float, 'cards_cost': float} or None if not qualified.
    """
    mins = int(log.get("minutes_played") or log.get("minutes") or 0)
    mid = int(log.get("match_id") or 0)
    b_info = bookings_map.get(mid, {}).get(player_id, {"yellow": 0, "red": 0})
    y_cards = int(b_info.get("yellow") or log.get("yellow_cards") or log.get("yellow") or 0)
    r_cards = int(b_info.get("red") or log.get("red_cards") or log.get("red") or 0)

    g = int(log.get("goals") or 0)
    a = int(log.get("assists") or 0)
    t_score = int(log.get("team_score") or 0)
    o_score = int(log.get("opp_score") or 0)

    pens_won = int(log.get("penalties_won") or 0)
    pens_conceded = int(log.get("penalties_conceded") or 0)
    pens_missed = int(log.get("penalties_missed") or 0)
    shots_ot = int(log.get("shots_ontarget") or 0)
    saves = int(log.get("saves") or 0)

    pos_upper = str(pos or "M").upper()
    is_gk_def = pos_upper in ("G", "GK", "D", "CB", "LB", "RB", "LWB", "RWB")
    is_mid = pos_upper in ("M", "CM", "DM", "AM", "LM", "RM")
    is_fwd = pos_upper in ("F", "FW", "CF", "ST", "RW", "LW")

    has_impact = (
        g > 0 or a > 0 or y_cards > 0 or r_cards > 0
        or pens_won > 0 or pens_conceded > 0 or pens_missed > 0
        or shots_ot > 0 or saves > 0
    )
    # If played less than 10 mins and had no decisive impact, do not score
    if mins < 10 and not has_impact:
        return None

    # Base match rating is 6.0
    base_overall = 6.0
    base_attack = 6.0
    base_defense = 6.0

    # 1. Goal & Assist Impact by Position
    if is_fwd:
        att_add = (g * 1.25) + (a * 0.70)
    elif is_mid:
        att_add = (g * 1.40) + (a * 0.80)
    else:  # Def / GK
        att_add = (g * 1.65) + (a * 0.90)

    base_attack += att_add
    base_overall += att_add

    # 2. Additional micro-metrics if present
    base_overall += (pens_won * 0.75)
    base_overall -= (pens_conceded * 1.10)
    base_overall -= (pens_missed * 1.15)
    if shots_ot > g:
        base_overall += (shots_ot - g) * 0.20
    if pos_upper in ("G", "GK"):
        base_overall += (saves * 0.35)

    # 3. Defense additions / penalties based on position
    if is_gk_def:
        if o_score == 0 and mins >= 60:
            def_bonus = 0.85
        elif o_score == 1:
            def_bonus = 0.15
        elif o_score >= 3:
            def_bonus = -0.35 * (o_score - 2)
        else:
            def_bonus = 0.0
        base_defense += def_bonus
        base_overall += def_bonus
    elif is_mid:
        if o_score == 0 and mins >= 60:
            def_bonus = 0.35
        elif o_score >= 4:
            def_bonus = -0.3
        else:
            def_bonus = 0.0
        base_defense += def_bonus
        base_overall += def_bonus * 0.5
    else:  # Attackers
        if o_score >= 4:
            base_overall -= 0.15

    # 4. Bookings penalty from match events
    cards_penalty = (y_cards * 0.5) + (r_cards * 1.8)
    base_overall -= cards_penalty

    # 5. Result adjustment
    if t_score > o_score:
        base_overall += 0.25
    elif t_score < o_score:
        base_overall -= 0.25

    return {
        "overall": max(3.0, min(10.0, round(base_overall, 1))),
        "attack": max(3.0, min(10.0, round(base_attack, 1))),
        "defense": max(3.0, min(10.0, round(base_defense, 1))),
        "cards_cost": round(cards_penalty, 2),
        "yellow": y_cards,
        "red": r_cards,
    }


def log_match_rating(
    log: Dict[str, Any],
    pos: str,
    bookings_map: Dict[int, Dict[int, Dict[str, int]]],
    player_id: int,
) -> Optional[float]:
    """Rating of one player match log as the match page shows it.

    Logs built by the player index carry ``match_rating`` (``compute_match_player_performances``: the same
    code as the match page); older logs without the key fall back to ``calculate_single_match_score``.
    ``None`` means the match is not rated (under 10 minutes without a decisive action).
    """
    if "match_rating" in log:
        value = log.get("match_rating")
        return float(value) if value is not None else None
    score = calculate_single_match_score(log, pos, bookings_map, player_id)
    return score.get("overall") if score else None


def calculate_detailed_match_score(
    stats: Dict[str, Any],
    pos: str,
    team_score: int = 0,
    opp_score: int = 0,
    opta: Optional[Dict[str, Any]] = None,
) -> Dict[str, float]:
    """
    Computes a comprehensive 0-10 single match performance rating for an actual completed match.
    Considers goals, assists, key passes, shots, fouls won, fouls committed, offsides, cards,
    penalties won, penalties conceded, penalties missed, saves, and clean sheets.

    With ``opta`` (the player's Opta match stats) the clean sheet uses the goals conceded while the player
    was on the pitch, and ``opta_rating_component`` adds defending, duels, ball security and progression.
    """
    mins = int(stats.get("minutes") or stats.get("minutes_played") or 0)
    g = int(stats.get("goals") or 0)
    a = int(stats.get("assists") or 0)
    shots_ot = int(stats.get("shots_ontarget") or 0)
    shots_total = int(stats.get("shots") or 0)
    shots_off = max(0, shots_total - shots_ot)
    key_passes = int(stats.get("key_passes") or 0)
    fouls_won = int(stats.get("fouls_won") or 0)
    fouls_lost = int(stats.get("fouls_committed") or 0)
    offs = int(stats.get("offsides") or 0)
    yc = int(stats.get("yellow_cards") or stats.get("yellow") or 0)
    rc = int(stats.get("red_cards") or stats.get("red") or 0)
    pens_won = int(stats.get("penalties_won") or 0)
    pens_conceded = int(stats.get("penalties_conceded") or 0)
    pens_missed = int(stats.get("penalties_missed") or 0)
    saves = int(stats.get("saves") or 0)

    pos_upper = str(pos or "M").upper()
    is_gk_def = pos_upper in ("G", "GK", "D", "CB", "LB", "RB", "LWB", "RWB")
    is_mid = pos_upper in ("M", "CM", "DM", "AM", "LM", "RM")
    is_fwd = pos_upper in ("F", "FW", "CF", "ST", "RW", "LW")

    has_impact = (
        g > 0 or a > 0 or yc > 0 or rc > 0 
        or pens_won > 0 or pens_conceded > 0 or pens_missed > 0 
        or shots_ot > 0 or saves > 0
    )
    if mins < 10 and not has_impact:
        return {"overall": None, "attack": None, "defense": None, "qualified": False}

    base = 6.0

    # 1. Goal & Assist Impact by Position
    if is_fwd:
        base += (g * 1.25) + (a * 0.70)
    elif is_mid:
        base += (g * 1.40) + (a * 0.80)
    else:  # Def / GK
        base += (g * 1.65) + (a * 0.90)

    # 2. Shots on target & attempts
    non_goal_sot = max(0, shots_ot - g)
    base += (non_goal_sot * 0.20) + (shots_off * 0.05)

    # 2b. Chance creation: key passes are passes leading to a shot other than a goal
    # (the pass behind a goal is already credited as an assist).
    base += key_passes * KEY_PASS_WEIGHT

    # 3. Penalties (Conceded / Missed / Won)
    base += (pens_won * 0.75)
    base -= (pens_conceded * 1.10)  # Penalty conceded penalty
    base -= (pens_missed * 1.15)    # Penalty missed penalty

    # 4. Fouls won / lost / offsides
    base += (fouls_won * 0.10)
    base -= (fouls_lost * 0.08)
    base -= (offs * 0.10)

    # 5. Goalkeeper Saves
    if pos_upper in ("G", "GK"):
        base += (saves * 0.35)

    # 6. Clean Sheet & Defense Resilience (goals conceded on the pitch when Opta stats exist)
    conceded = int(opta.get("goals_conceded") or 0) if opta is not None else opp_score
    if is_gk_def:
        if conceded == 0 and mins >= 60:
            base += 0.85
        elif conceded == 1:
            base += 0.15
        elif conceded >= 3:
            base -= (conceded - 2) * 0.35
    elif is_mid:
        if conceded == 0 and mins >= 60:
            base += 0.35
        elif conceded >= 4:
            base -= 0.30

    # 7. Disciplinary Cards
    base -= (yc * 0.50) + (rc * 1.80)

    # 8. Team Result
    if team_score > opp_score:
        base += 0.25
    elif team_score < opp_score:
        base -= 0.25

    # 9. Opta actions the event feeds cannot see (centred on the position average)
    if opta is not None:
        base += opta_rating_component(opta, pos)

    final_score = max(3.0, min(10.0, round(base, 1)))
    return {
        "overall": final_score,
        "attack": round(max(3.0, min(10.0, base + (g * 0.3) + (a * 0.2) + (key_passes * 0.05))), 1),
        "defense": round(max(3.0, min(10.0, base - (g * 0.2))), 1),
    }


def score_external_player_entry(
    entry: Dict[str, Any],
    team_score: Optional[int] = 0,
    opp_score: Optional[int] = 0,
    pos: Optional[str] = None,
) -> Optional[Dict[str, float]]:
    """Score a TheStatsAPI / UEFA player_stats entry with the central PL rating formula.

    Uses only the stat intersection available in both Premier League and European feeds
    so ratings stay on one comparable 3.0-10.0 scale across all competitions.
    """
    mins = int(entry.get("minutes_played") or 0)
    shooting = entry.get("shooting") or {}
    passing = entry.get("passing") or {}
    general = entry.get("general") or {}
    gk = entry.get("goalkeeping") or {}

    goals = int(shooting.get("goals") or 0)
    assists = int(passing.get("assists") or 0)
    # UEFA / TheStatsAPI key passes include the assists (key_passes >= assists in practice);
    # subtract them so a goal's pass is credited once, as in the PL stream count.
    key_passes = max(0, int(passing.get("key_passes") or 0) - assists)
    shots = int(shooting.get("total_shots") or 0)
    shots_ot = int(shooting.get("shots_on_target") or 0)
    yc = int(general.get("yellow_cards") or 0)
    rc = int(general.get("red_cards") or 0)
    saves = int(gk.get("saves") or 0)

    has_impact = goals > 0 or assists > 0 or yc > 0 or rc > 0 or shots_ot > 0 or saves > 0
    if mins < 10 and not has_impact:
        return None

    stats = {
        "minutes": mins,
        "goals": goals,
        "assists": assists,
        "shots": shots,
        "shots_ontarget": shots_ot,
        "key_passes": key_passes,
        "fouls_committed": int(general.get("fouls") or 0),
        "fouls_won": int(general.get("was_fouled") or 0),
        "offsides": int(general.get("offsides") or 0),
        "yellow_cards": yc,
        "red_cards": rc,
        "penalties_won": 0,
        "penalties_conceded": 0,
        "penalties_missed": 0,
        "saves": saves,
    }
    resolved_pos = pos or entry.get("position") or "M"
    return calculate_detailed_match_score(
        stats,
        resolved_pos,
        team_score=int(team_score or 0),
        opp_score=int(opp_score or 0),
    )


def get_player_dynamic_rating(
    player_id: int,
    season: Optional[str] = None,
    as_of_match_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Computes a player's dynamic 0-10 rating using 70% Recent Form (EWMA last 5)
    + 30% Season Baseline, strictly prior to as_of_match_id (no future data leakage).
    """
    all_logs = get_all_player_logs()
    reg = get_all_players_registry()
    bookings_map = get_match_bookings_map()

    p_info = reg.get(player_id, {})
    p_pos = p_info.get("position") or "M"
    p_name = p_info.get("name") or f"Oyuncu #{player_id}"
    shirt = p_info.get("shirt")

    p_logs = all_logs.get(str(player_id), [])
    if not p_logs:
        return {
            "player_id": player_id,
            "name": p_name,
            "position": p_pos,
            "shirt": shirt,
            "overall_rating": 6.0,
            "attack_rating": 6.0,
            "defense_rating": 6.0,
            "cards_risk": 3.0,
            "form_label": "Yeterli Veri Yok",
            "trend": "stable",
            "recent_scores": [],
        }

    # Filter logs prior to as_of_match_id if specified
    valid_logs: List[Dict[str, Any]] = []
    for l in p_logs:
        if as_of_match_id and int(l.get("match_id", 0)) == as_of_match_id:
            break
        valid_logs.append(l)

    # Filter by season if requested
    season_logs = [l for l in valid_logs if not season or l.get("season") == season]
    if not season_logs and valid_logs:
        season_logs = valid_logs

    # Compute scores for qualified matches (>= 10 mins or decisive impact)
    scored_matches: List[Dict[str, Any]] = []
    for l in valid_logs:
        m_score = calculate_single_match_score(l, p_pos, bookings_map, player_id)
        if "match_rating" in l:
            # Same per-match rating the match page and the player profile show; cards still come from m_score.
            if l.get("match_rating") is None:
                continue
            m_score = {
                **(m_score or {"cards_cost": 0.0, "yellow": 0, "red": 0}),
                "overall": float(l["match_rating"]),
                "attack": float(l.get("match_attack_rating") or l["match_rating"]),
                "defense": float(l.get("match_defense_rating") or l["match_rating"]),
            }
        if m_score is not None:
            scored_matches.append({**l, **m_score})

    if not scored_matches:
        return {
            "player_id": player_id,
            "name": p_name,
            "position": p_pos,
            "shirt": shirt,
            "overall_rating": 6.0,
            "attack_rating": 6.0,
            "defense_rating": 6.0,
            "cards_risk": 3.0,
            "form_label": "Lig Ortalaması",
            "trend": "stable",
            "recent_scores": [6.0],
        }

    # 1. Season Baseline (%30 weight)
    season_scored = [m for m in scored_matches if not season or m.get("season") == season]
    if len(season_scored) < 3:
        season_scored = scored_matches

    season_avg_overall = sum(m["overall"] for m in season_scored) / len(season_scored)
    season_avg_att = sum(m["attack"] for m in season_scored) / len(season_scored)
    season_avg_def = sum(m["defense"] for m in season_scored) / len(season_scored)

    # 2. Recent Form - Son 5 Maç EWMA (%70 weight)
    recent_5 = scored_matches[-5:]
    n_recent = len(recent_5)
    if n_recent == 5:
        weights = [0.10, 0.15, 0.20, 0.25, 0.30]
    else:
        # Normalized linear progression
        raw_w = [i + 1 for i in range(n_recent)]
        w_sum = sum(raw_w)
        weights = [w / w_sum for w in raw_w]

    recent_ewma_overall = sum(w * m["overall"] for w, m in zip(weights, recent_5))
    recent_ewma_att = sum(w * m["attack"] for w, m in zip(weights, recent_5))
    recent_ewma_def = sum(w * m["defense"] for w, m in zip(weights, recent_5))

    # 3. Composite 70/30 Ratings
    composite_overall = round(0.70 * recent_ewma_overall + 0.30 * season_avg_overall, 2)
    composite_att = round(0.70 * recent_ewma_att + 0.30 * season_avg_att, 2)
    composite_def = round(0.70 * recent_ewma_def + 0.30 * season_avg_def, 2)

    # 4. Cards & Aggression Risk (0 to 10 scale)
    total_mins = sum(int(m.get("minutes_played") or 0) for m in scored_matches)
    total_y = sum(m.get("yellow", 0) for m in scored_matches)
    total_r = sum(m.get("red", 0) for m in scored_matches)
    cards_per_90 = ((total_y + 2.0 * total_r) / max(90, total_mins)) * 90.0

    # Scale cards_per_90: 0.18 is league average (~4.0), 0.35+ is elite aggressive (7.5 - 9.5)
    cards_risk = min(10.0, max(0.5, round(cards_per_90 * 22.0, 1)))

    # Trend (Son 2 maç vs önceki 3 maç)
    if len(recent_5) >= 4:
        last2_avg = sum(m["overall"] for m in recent_5[-2:]) / 2.0
        prev_avg = sum(m["overall"] for m in recent_5[:-2]) / len(recent_5[:-2])
        if last2_avg - prev_avg > 0.4:
            trend = "up"
        elif prev_avg - last2_avg > 0.4:
            trend = "down"
        else:
            trend = "stable"
    else:
        trend = "stable"

    form_label = (
        "Yıldız Formda" if composite_overall >= 7.8 else (
            "Formda" if composite_overall >= 6.8 else (
                "Normal" if composite_overall >= 5.8 else "Düşüşte"
            )
        )
    )

    return {
        "player_id": player_id,
        "name": p_name,
        "position": p_pos,
        "shirt": shirt,
        "overall_rating": composite_overall,
        "attack_rating": composite_att,
        "defense_rating": composite_def,
        "cards_risk": cards_risk,
        "form_label": form_label,
        "trend": trend,
        "recent_scores": [m["overall"] for m in recent_5],
    }


def get_team_starting_xi(
    team_id: int,
    match_id: Optional[int] = None,
    season: str = DEFAULT_SEASON,
) -> Tuple[bool, List[Dict[str, Any]]]:
    """
    Returns (is_official, starters_list).
    If match_id has official teamLists lineup in raw matches, returns (True, starters).
    Otherwise returns (False, projected_starting_xi) computed from most frequent starters.
    """
    if match_id:
        from src.ingest.files import read_json_file, resolve_match_file

        path = resolve_match_file(MATCHES_RAW_DIR, match_id, "details")
        if path is not None:
            try:
                d = read_json_file(path)
                teams_info = d.get("teams", [])
                for idx, tl in enumerate(d.get("teamLists") or []):
                    if not tl or not isinstance(tl, dict):
                        continue
                    t_id = tl.get("teamId")
                    if not t_id and idx < len(teams_info):
                        t_id = teams_info[idx].get("team", {}).get("id")
                    
                    if t_id and int(t_id) == int(team_id):
                        lineup = tl.get("lineup") or []
                        if len(lineup) == 11:
                            starters = []
                            for p in lineup:
                                pid = int(p["id"])
                                ratings = get_player_dynamic_rating(pid, season, as_of_match_id=match_id)
                                starters.append({
                                    "id": pid,
                                    "name": p.get("name", {}).get("display") or ratings["name"],
                                    "matchPosition": p.get("matchPosition") or ratings["position"],
                                    "shirt": p.get("matchShirtNumber") or ratings["shirt"],
                                    "captain": p.get("captain", False),
                                    **ratings,
                                })
                            return True, starters
            except Exception as e:
                logger.warning(f"Error reading match details for match {match_id}: {e}")

    # Fallback to Projected Starting XI (Muhtemel 11)
    all_logs = get_all_player_logs()
    reg = get_all_players_registry()

    starter_counts: Dict[int, int] = defaultdict(int)
    for pid_str, logs in all_logs.items():
        pid = int(pid_str)
        t_logs = [l for l in logs if int(l.get("team_id") or 0) == team_id and (not season or l.get("season") == season)]
        for l in t_logs[-8:]:  # look at last 8 games
            if l.get("started"):
                starter_counts[pid] += 1

    # Sort candidates by start frequency
    sorted_candidates = sorted(starter_counts.items(), key=lambda x: x[1], reverse=True)

    # Pick 1 GK, 4 DEF, 3-4 MID, 2-3 FWD to form a sensible 11
    gks, defs, mids, fwds = [], [], [], []
    for pid, _ in sorted_candidates:
        p_info = reg.get(pid, {})
        pos = p_info.get("position", "M").upper()
        if pos in ("G", "GK"):
            if len(gks) < 1:
                gks.append(pid)
        elif pos in ("D", "CB", "LB", "RB", "LWB", "RWB"):
            if len(defs) < 4:
                defs.append(pid)
        elif pos in ("M", "CM", "DM", "AM", "LM", "RM"):
            if len(mids) < 4:
                mids.append(pid)
        else:
            if len(fwds) < 2:
                fwds.append(pid)

    chosen_pids = (gks + defs + mids + fwds)[:11]
    # Fill up if less than 11
    if len(chosen_pids) < 11:
        for pid, _ in sorted_candidates:
            if pid not in chosen_pids and len(chosen_pids) < 11:
                chosen_pids.append(pid)

    starters = []
    for pid in chosen_pids:
        ratings = get_player_dynamic_rating(pid, season)
        starters.append({
            "id": pid,
            "name": ratings["name"],
            "matchPosition": ratings["position"],
            "shirt": ratings["shirt"],
            "captain": False,
            **ratings,
        })

    return False, starters


def analyze_match_starting_xis(
    home_id: int,
    away_id: int,
    match_id: Optional[int] = None,
    season: str = DEFAULT_SEASON,
    referee_avg_cards: float = 4.15,
) -> Dict[str, Any]:
    """
    Analyzes starting XIs for both teams, computes team-level form aggregates,
    and returns transparent model impact modifiers.
    """
    is_home_official, home_starters = get_team_starting_xi(team_id=home_id, match_id=match_id, season=season)
    is_away_official, away_starters = get_team_starting_xi(team_id=away_id, match_id=match_id, season=season)
    is_official = is_home_official and is_away_official

    # Team aggregate metrics (mean of 11 starters)
    h_overall = round(sum(p["overall_rating"] for p in home_starters) / max(1, len(home_starters)), 2)
    a_overall = round(sum(p["overall_rating"] for p in away_starters) / max(1, len(away_starters)), 2)

    # Attackers + Midfielders attack rating
    h_att = round(sum(p["attack_rating"] for p in home_starters if p["position"] in ("F", "M")) / max(1, len([p for p in home_starters if p["position"] in ("F", "M")])), 2)
    a_att = round(sum(p["attack_rating"] for p in away_starters if p["position"] in ("F", "M")) / max(1, len([p for p in away_starters if p["position"] in ("F", "M")])), 2)

    # Defenders + Goalkeeper defense rating
    h_def = round(sum(p["defense_rating"] for p in home_starters if p["position"] in ("D", "G")) / max(1, len([p for p in home_starters if p["position"] in ("D", "G")])), 2)
    a_def = round(sum(p["defense_rating"] for p in away_starters if p["position"] in ("D", "G")) / max(1, len([p for p in away_starters if p["position"] in ("D", "G")])), 2)

    # Aggression / Cards Risk
    h_card_risk = round(sum(p["cards_risk"] for p in home_starters) / max(1, len(home_starters)), 1)
    a_card_risk = round(sum(p["cards_risk"] for p in away_starters) / max(1, len(away_starters)), 1)
    match_card_risk = round((h_card_risk + a_card_risk) / 2.0, 1)

    # Top in-form players
    h_top = sorted(home_starters, key=lambda x: x["overall_rating"], reverse=True)[:2]
    a_top = sorted(away_starters, key=lambda x: x["overall_rating"], reverse=True)[:2]

    # Calculate Modulators (Deviation from 6.2 league starting XI benchmark)
    BENCHMARK = 6.20

    # 1. Goal lambda modifiers
    # High attack form vs opposing weak defense yields positive goal delta
    delta_home_goals = round(((h_att - BENCHMARK) * 0.35) - ((a_def - BENCHMARK) * 0.20), 2)
    delta_away_goals = round(((a_att - BENCHMARK) * 0.35) - ((h_def - BENCHMARK) * 0.20), 2)

    # 2. 1X2 Win Probability Modifiers (swing percentage points)
    overall_diff = h_overall - a_overall
    delta_home_win_pct = round(overall_diff * 4.5, 1)
    delta_away_win_pct = round(-overall_diff * 4.5, 1)

    # 3. Cards Expectation Modifier
    # Average team card risk is ~4.0. If combined card risk is 6.5+, extra cards expected
    ref_factor = (referee_avg_cards / 4.15) if referee_avg_cards else 1.0
    cards_deviation = (match_card_risk - 4.0) * 0.45 * ref_factor
    delta_cards = round(cards_deviation, 1)

    # Summary label
    status_label = "Resmi Kadrolar Açıklandı" if is_official else "Muhtemel 11'ler Baz Alındı"
    impact_bullets = []
    if delta_home_goals != 0:
        sign = "+" if delta_home_goals > 0 else ""
        impact_bullets.append(f"Ev Gol Etkisi: {sign}{delta_home_goals}")
    if delta_away_goals != 0:
        sign = "+" if delta_away_goals > 0 else ""
        impact_bullets.append(f"Dep Gol Etkisi: {sign}{delta_away_goals}")
    if delta_cards != 0:
        sign = "+" if delta_cards > 0 else ""
        impact_bullets.append(f"Kart Beklentisi: {sign}{delta_cards} Kart")

    return {
        "is_official": is_official,
        "status_label": status_label,
        "summary_text": " · ".join(impact_bullets) if impact_bullets else "Dengeli İlk 11 Formu",
        "home_xi": {
            "overall_rating": h_overall,
            "team_overall": h_overall,
            "attack_rating": h_att,
            "team_attack": h_att,
            "defense_rating": h_def,
            "team_defense": h_def,
            "cards_risk": h_card_risk,
            "team_cards_risk": h_card_risk,
            "starters": home_starters,
            "top_performers": [{"name": p["name"], "rating": p["overall_rating"]} for p in h_top],
        },
        "away_xi": {
            "overall_rating": a_overall,
            "team_overall": a_overall,
            "attack_rating": a_att,
            "team_attack": a_att,
            "defense_rating": a_def,
            "team_defense": a_def,
            "cards_risk": a_card_risk,
            "team_cards_risk": a_card_risk,
            "starters": away_starters,
            "top_performers": [{"name": p["name"], "rating": p["overall_rating"]} for p in a_top],
        },
        "lineup_impact": {
            "delta_home_goals": delta_home_goals,
            "delta_away_goals": delta_away_goals,
            "delta_cards": delta_cards,
            "delta_home_win_pct": delta_home_win_pct,
            "delta_away_win_pct": delta_away_win_pct,
            "match_card_risk": match_card_risk,
            "impact_bullets": impact_bullets,
            "summary_text": " · ".join(impact_bullets) if impact_bullets else "Dengeli İlk 11 Formu",
        },
        "modulators": {
            "delta_home_goals": delta_home_goals,
            "delta_away_goals": delta_away_goals,
            "delta_cards": delta_cards,
            "delta_home_win_pct": delta_home_win_pct,
            "delta_away_win_pct": delta_away_win_pct,
            "match_card_risk": match_card_risk,
            "summary_text": " · ".join(impact_bullets) if impact_bullets else "Dengeli İlk 11 Formu",
        }
    }
