"""La Liga match page payload built from the stored LaLiga match page and ESPN summary.

Lineups, timeline and per-player basics come from the ESPN summary (``ESPN:summary``); photos, captain, formation and
head coach from the LaLiga match page (``LALIGA:match``, 2023/24 on), whose Opta team totals fill the team statistics
(the same categories as the Premier League, without xG: no free La Liga feed has it). Older matches fall back to
ESPN's team statistics. The response has the same shape as the other competitions' match pages.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from src.api.bundesliga_match_details import _position, build_player_stats, build_team_stats, build_timeline, lineups_from_espn
from src.api.opta_team_stats import opta_team_stat_categories
from src.ingest.derived_payloads import laliga_people

SOURCE_LABEL = "LaLiga ve ESPN"


def _bench_position(raw: Optional[str]) -> Optional[str]:
    return None if (raw or "").upper() in {"", "SUB"} else _position(raw)


def _formation(raw) -> Optional[str]:
    """LaLiga writes "352"; the other match pages show "3-5-2"."""
    text = str(raw or "").strip()
    return "-".join(text) if text.isdigit() else (text or None)


def _opta_side(page: Dict[str, Any], side: str) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for key, value in ((page.get("stats") or {}).get(side) or {}).items():
        try:
            out[key] = float(value)
        except (TypeError, ValueError):
            continue
    return out


def build_laliga_match_details(match: Dict[str, Any], laliga: Dict[str, Dict[str, Any]], espn: Dict[str, Dict[str, Any]],
                               odds: List[Dict[str, Any]]) -> Dict[str, Any]:
    summary = espn.get("summary") or {}
    page = laliga.get("match") or {}
    people = laliga_people(page)
    for side in ("home", "away"):
        people[side]["formation"] = _formation(page.get(f"{side}_formation"))
    lineups = lineups_from_espn(summary, match, people, bench_position=_bench_position) if summary else []
    has_opta = bool((page.get("stats") or {}).get("home") and (page.get("stats") or {}).get("away"))
    if has_opta:
        team_stats = opta_team_stat_categories(_opta_side(page, "home"), _opta_side(page, "away"), xg_label=None)
    else:
        team_stats = build_team_stats(None, summary) if summary else []
    return {
        "metadata": {
            "match_id": match["match_id"], "kickoff_label": match["kickoff_label"], "ground": match["ground_name"] or summary.get("venue"),
            "referee": match["referee_name"] or summary.get("referee"), "attendance": summary.get("attendance"), "weather": None,
            "home_xg": None, "away_xg": None, "total_xg": None, "xg_source": None,
            "stats_source": SOURCE_LABEL if (has_opta or summary) else None,
        },
        "lineups": lineups,
        "team_stats": team_stats,
        "player_stats": build_player_stats(summary, match, lineups) if summary else {"home": [], "away": []},
        "events": [],
        "timeline": build_timeline(summary, match, lineups) if summary else [],
        "odds": odds,
    }
