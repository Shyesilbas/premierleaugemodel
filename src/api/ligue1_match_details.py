"""Ligue 1 match page payload built from the stored LFP match document and ESPN summary.

Lineups, timeline and per-player basics come from the ESPN summary (``ESPN:summary``); role, nationality, formation and
head coach from the LFP match document (``LFP:match``), whose per-player Opta counts, summed per side, fill the team
statistics categories under the Premier League's Opta names (with LFP's xG from 2024/25). A match without an LFP
document falls back to ESPN's team statistics. The response has the same shape as the other competitions' match pages.
"""

from __future__ import annotations

from typing import Any, Dict, List

from src.api.bundesliga_match_details import build_player_stats, build_team_stats, build_timeline, lineups_from_espn
from src.api.laliga_match_details import _bench_position
from src.api.opta_team_stats import opta_team_stat_categories
from src.ingest.derived_payloads import lfp_expected_goals, lfp_opta_sides, lfp_people

SOURCE_LABEL = "LFP (Opta) ve ESPN"
XG_LABEL = "LFP Beklenen Gol (xG)"


def build_ligue1_match_details(match: Dict[str, Any], lfp: Dict[str, Dict[str, Any]], espn: Dict[str, Dict[str, Any]],
                               odds: List[Dict[str, Any]]) -> Dict[str, Any]:
    summary = espn.get("summary") or {}
    page = lfp.get("match") or {}
    people = lfp_people(page)
    lineups = lineups_from_espn(summary, match, people, bench_position=_bench_position) if summary else []
    sides = lfp_opta_sides(page)
    xg = lfp_expected_goals(page)
    if sides:
        team_stats = opta_team_stat_categories(sides["home"], sides["away"], (xg or {}).get("home"), (xg or {}).get("away"),
                                               xg_label=XG_LABEL if xg else None, only_present=True)
    else:
        team_stats = build_team_stats(None, summary) if summary else []
    return {
        "metadata": {
            "match_id": match["match_id"], "kickoff_label": match["kickoff_label"], "ground": match["ground_name"] or summary.get("venue"),
            "referee": match["referee_name"] or summary.get("referee"), "attendance": summary.get("attendance") or None, "weather": None,
            "home_xg": (xg or {}).get("home"), "away_xg": (xg or {}).get("away"),
            "total_xg": round(xg["home"] + xg["away"], 2) if xg else None, "xg_source": "LFP" if xg else None,
            "stats_source": SOURCE_LABEL if (sides or summary) else None,
        },
        "lineups": lineups,
        "team_stats": team_stats,
        "player_stats": build_player_stats(summary, match, lineups) if summary else {"home": [], "away": []},
        "events": [],
        "timeline": build_timeline(summary, match, lineups) if summary else [],
        "odds": odds,
    }
