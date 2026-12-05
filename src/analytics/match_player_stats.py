"""Per-player match statistics and ratings for Premier League matches: one code path for the match page
(`src/api/routes/matches.py`) and the offline player index (`src/processing/build_player_index.py`), so a
player's rating is the same on the match page, the player profile, the compare page and the stats views.

Inputs are the PulseLive details payload (lineups, goals, assists, cards, substitutions), the play-by-play
stream (shots, key passes, fouls, offsides, penalties, estimated saves) and, for matches from 5 Dec 2026,
the Opta per-player stats file, which replaces the stream counts and adds the Opta rating component.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.analytics.player_ratings import OPTA_DISPLAY_FIELDS, calculate_detailed_match_score

logger = logging.getLogger("match_player_stats")


def parse_detail_events(det_events: List[Dict[str, Any]]) -> Dict[str, Dict[int, int]]:
    """Parse match events (goals, assists, cards, subs) from details JSON."""
    sub_on: Dict[int, int] = {}
    sub_off: Dict[int, int] = {}
    goals: Dict[int, int] = {}
    assists: Dict[int, int] = {}
    yc: Dict[int, int] = {}
    rc: Dict[int, int] = {}
    for ev in det_events:
        etype = ev.get("type")
        pid = ev.get("personId")
        clk = ev.get("clock", {}).get("label", "")
        min_v = 0
        if clk:
            try:
                min_v = int(clk.split("'")[0].split("+")[0])
            except Exception:
                pass
        if etype in ("G", "P"):
            # The PL feed has no standalone assist event: the assister rides on the
            # scoring event as `assistId`. Penalty goals arrive as type "P".
            if pid:
                goals[pid] = goals.get(pid, 0) + 1
            aid = ev.get("assistId")
            if aid:
                assists[aid] = assists.get(aid, 0) + 1
        elif etype == "S" and pid:
            if ev.get("description") == "ON":
                sub_on[pid] = min_v
            elif ev.get("description") == "OFF":
                sub_off[pid] = min_v
        elif etype == "B" and pid:
            if ev.get("description") == "Y":
                yc[pid] = yc.get(pid, 0) + 1
            elif ev.get("description") in ("R", "YR"):
                # "YR" is a second-yellow dismissal: the first "Y" event already counted the yellow.
                rc[pid] = rc.get(pid, 0) + 1
    return {
        "sub_on": sub_on,
        "sub_off": sub_off,
        "goals": goals,
        "assists": assists,
        "yc": yc,
        "rc": rc,
    }


def parse_stream_events(
    stream_events: List[Dict[str, Any]], team_lists: List[Dict[str, Any]]
) -> Dict[str, Dict[int, int]]:
    """Count player shots, key passes, fouls, penalties, offsides and saves from play-by-play stream events."""
    fouls_lost: Dict[int, int] = {}
    key_passes: Dict[int, int] = {}
    fouls_won: Dict[int, int] = {}
    shots: Dict[int, int] = {}
    shots_ot: Dict[int, int] = {}
    offsides: Dict[int, int] = {}
    pens_won: Dict[int, int] = {}
    pens_conceded: Dict[int, int] = {}
    pens_missed: Dict[int, int] = {}
    saves: Dict[int, int] = {}

    player_team_map: Dict[int, Any] = {}
    team_gk_map: Dict[Any, int] = {}
    for tl in team_lists:
        if not tl or not isinstance(tl, dict):
            continue
        tid = tl.get("teamId")
        for p in tl.get("lineup", []):
            pid = p.get("id")
            if pid:
                player_team_map[pid] = tid
                pos = p.get("matchPosition") or p.get("info", {}).get("position") or "M"
                if pos in ("G", "GK") and tid not in team_gk_map:
                    team_gk_map[tid] = pid
        for p in tl.get("substitutes", []):
            pid = p.get("id")
            if pid:
                player_team_map[pid] = tid

    team_ids_list = list(team_gk_map.keys())
    for se in stream_events:
        stype = se.get("type", "")
        stext = se.get("text", "")
        pids = se.get("playerIds", [])
        if not pids:
            continue
        p0 = pids[0]
        if stype == "free kick lost":
            fouls_lost[p0] = fouls_lost.get(p0, 0) + 1
        elif stype == "free kick won":
            fouls_won[p0] = fouls_won.get(p0, 0) + 1
        elif stype in ["goal", "attempt saved", "miss", "attempt blocked", "post"]:
            # Key pass = a non-goal shot the player set up ("Assisted by" puts the passer second in
            # playerIds); the pass behind a goal is already an assist from the details feed.
            if stype != "goal" and len(pids) > 1 and "Assisted by" in stext:
                key_passes[pids[1]] = key_passes.get(pids[1], 0) + 1
            if stype == "post":
                continue
            shots[p0] = shots.get(p0, 0) + 1
            if stype in ["goal", "attempt saved"]:
                shots_ot[p0] = shots_ot.get(p0, 0) + 1
            if stype == "attempt saved":
                shooter_tid = player_team_map.get(p0)
                opp_tid = next((t for t in team_ids_list if t != shooter_tid), None)
                if opp_tid and opp_tid in team_gk_map:
                    opp_gk_id = team_gk_map[opp_tid]
                    saves[opp_gk_id] = saves.get(opp_gk_id, 0) + 1
        elif stype == "offside":
            offsides[p0] = offsides.get(p0, 0) + 1
        elif stype == "penalty lost":
            pens_conceded[p0] = pens_conceded.get(p0, 0) + 1
        elif stype == "penalty won":
            pens_won[p0] = pens_won.get(p0, 0) + 1
        elif stype in ["penalty miss", "penalty saved"] or "penalty missed" in stext.lower():
            pens_missed[p0] = pens_missed.get(p0, 0) + 1

    return {
        "fouls_lost": fouls_lost,
        "fouls_won": fouls_won,
        "key_passes": key_passes,
        "shots": shots,
        "shots_ot": shots_ot,
        "offsides": offsides,
        "pens_won": pens_won,
        "pens_conceded": pens_conceded,
        "pens_missed": pens_missed,
        "saves": saves,
    }


def load_match_player_opta(matches_dir: Path, match_id: int) -> Dict[int, Dict[str, Any]]:
    """Opta per-player stats of a PL match (``<match>_playerstats``), keyed by player id; empty when absent."""
    from src.ingest.files import read_json_file, resolve_match_file

    path = resolve_match_file(matches_dir, match_id, "playerstats")
    if path is None:
        return {}
    try:
        players = (read_json_file(path) or {}).get("players") or {}
        return {int(pid): stats for pid, stats in players.items() if isinstance(stats, dict)}
    except Exception as e:
        logger.warning(f"Unreadable player stats for match {match_id}: {e}")
        return {}


def build_player_match_stats(
    pid: Any,
    mins: int,
    ev_counts: Dict[str, Dict[int, int]],
    st_counts: Dict[str, Dict[int, int]],
    opta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Assemble per-player match counting stats; Opta stats, when present, replace the event-derived counts."""
    stats = event_player_match_stats(pid, mins, ev_counts, st_counts)
    if opta is None:
        stats["detail_stats"] = None
        return stats

    def _n(key: str) -> int:
        return int(opta.get(key) or 0)

    stats.update({
        "minutes": _n("mins_played") or mins,
        "shots": _n("total_scoring_att"),
        "shots_ontarget": _n("ontarget_scoring_att"),
        # Opta counts the goal's pass inside total_att_assist; key passes here exclude assists.
        "key_passes": max(0, _n("total_att_assist") - stats["assists"]),
        "fouls_committed": _n("fouls"),
        "fouls_won": _n("was_fouled"),
        "offsides": _n("total_offside"),
        "saves": _n("saves"),
        "goals_conceded": _n("goals_conceded"),
        # Same flat keys the UEFA match feed uses, so the player profile match modal reads both.
        "passes": _n("total_pass"),
        "accurate_passes": _n("accurate_pass"),
        "touches": _n("touches"),
        "tackles": _n("won_tackle"),
        "interceptions": _n("interception"),
        "clearances": _n("total_clearance"),
        "ball_recoveries": _n("ball_recovery"),
        "duels_won": _n("duel_won"),
        "duels_lost": _n("duel_lost"),
    })
    stats["detail_stats"] = {key: opta.get(key) or 0 for key in OPTA_DISPLAY_FIELDS}
    return stats


def event_player_match_stats(
    pid: Any,
    mins: int,
    ev_counts: Dict[str, Dict[int, int]],
    st_counts: Dict[str, Dict[int, int]],
) -> Dict[str, Any]:
    """Per-player counting stats from the details events and the play-by-play stream."""
    return {
        "minutes": mins,
        "goals": ev_counts["goals"].get(pid, 0),
        "assists": ev_counts["assists"].get(pid, 0),
        "shots": st_counts["shots"].get(pid, 0),
        "shots_ontarget": st_counts["shots_ot"].get(pid, 0),
        "key_passes": st_counts["key_passes"].get(pid, 0),
        "fouls_committed": st_counts["fouls_lost"].get(pid, 0),
        "fouls_won": st_counts["fouls_won"].get(pid, 0),
        "offsides": st_counts["offsides"].get(pid, 0),
        "yellow_cards": ev_counts["yc"].get(pid, 0),
        "red_cards": ev_counts["rc"].get(pid, 0),
        "penalties_won": st_counts["pens_won"].get(pid, 0),
        "penalties_conceded": st_counts["pens_conceded"].get(pid, 0),
        "penalties_missed": st_counts["pens_missed"].get(pid, 0),
        "saves": st_counts["saves"].get(pid, 0),
    }


def match_position(player: Dict[str, Any]) -> str:
    """Position a player is rated at: the match position, else the feed's player position, else midfielder."""
    return player.get("matchPosition") or (player.get("info") or {}).get("position") or "M"


def compute_match_player_performances(
    details: Dict[str, Any],
    stream_events: List[Dict[str, Any]],
    opta_map: Optional[Dict[int, Dict[str, Any]]] = None,
) -> Dict[int, Dict[str, Any]]:
    """Stats and rating of every player who took part in a finished match, keyed by player id.

    Starters play until their substitution minute (90 otherwise); substitutes who came on play from their
    entry minute (at least 1); Opta minutes replace both when present. Unused substitutes are left out.
    Each value: ``{"side", "is_starter", "position", "stats", "rating", "attack_rating", "defense_rating"}``
    where ``rating`` is ``None`` for players under 10 minutes without a decisive action.
    """
    teams_info = details.get("teams") or []
    team_lists = details.get("teamLists") or []
    ev_counts = parse_detail_events(details.get("events") or [])
    st_counts = parse_stream_events(stream_events, team_lists)
    opta_map = opta_map or {}
    sub_on, sub_off = ev_counts["sub_on"], ev_counts["sub_off"]
    out: Dict[int, Dict[str, Any]] = {}
    for idx, tl in enumerate(team_lists):
        if not tl or not isinstance(tl, dict):
            continue
        score = teams_info[idx].get("score") if idx < len(teams_info) else None
        opp_score = teams_info[1 - idx].get("score") if len(teams_info) > 1 and (1 - idx) < len(teams_info) else None
        side = "home" if idx == 0 else "away"
        entries = [(p, True) for p in tl.get("lineup") or []] + [(p, False) for p in tl.get("substitutes") or []]
        for player, is_starter in entries:
            pid = player.get("id")
            if not pid:
                continue
            if is_starter:
                mins = sub_off.get(pid, 90)
            elif pid in sub_on:
                mins = max(1, 90 - sub_on[pid])
            else:
                continue
            opta = opta_map.get(int(pid))
            pos = match_position(player)
            stats = build_player_match_stats(pid, mins, ev_counts, st_counts, opta)
            perf = calculate_detailed_match_score(stats, pos, team_score=score or 0, opp_score=opp_score or 0, opta=opta)
            out[int(pid)] = {
                "side": side,
                "is_starter": is_starter,
                "position": pos,
                "stats": stats,
                "rating": perf.get("overall"),
                "attack_rating": perf.get("attack"),
                "defense_rating": perf.get("defense"),
            }
    return out
