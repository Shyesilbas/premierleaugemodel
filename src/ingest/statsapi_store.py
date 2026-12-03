"""Writers for TheStatsAPI files stored before the project stopped using that API (no network, no key).

``load_thestatsapi_league`` uses these to load a national league's saved files into the database: headline match
totals and xG into ``matches`` / ``external_match_xg``, and bookmaker odds into ``external_match_odds``.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

PROVIDER = "TheStatsAPI"


def parse_price(val: Any) -> float | None:
    try:
        return float(val) if val not in (None, "", "null") else None
    except (ValueError, TypeError):
        return None


def store_bookmaker_odds(
    conn: Any,
    match_id: int,
    provider_match_id: str,
    season_id: str,
    bookmakers: list[dict[str, Any]],
    fetched_at: str,
) -> list[str]:
    """Upsert one row per bookmaker into external_match_odds; returns the bookmaker names saved."""
    bm_names: list[str] = []

    for bm in bookmakers:
        bm_name = bm.get("bookmaker") or "unknown"
        markets = bm.get("markets") or {}
        mo = markets.get("match_odds") or markets.get("1x2") or {}
        tg = markets.get("total_goals", {}).get("2.5", {}) or markets.get("over_under_2_5", {})
        btts = markets.get("btts") or markets.get("both_teams_to_score") or {}
        corn = markets.get("match_corners", {}).get("9.5", {})
        card = markets.get("total_cards", {}).get("4.5", {}) or markets.get("total_cards", {}).get("3.5", {})

        # 1X2
        h_open = parse_price(mo.get("home", {}).get("opening"))
        d_open = parse_price(mo.get("draw", {}).get("opening"))
        a_open = parse_price(mo.get("away", {}).get("opening"))
        h_last = parse_price(mo.get("home", {}).get("last_seen"))
        d_last = parse_price(mo.get("draw", {}).get("last_seen"))
        a_last = parse_price(mo.get("away", {}).get("last_seen"))

        # Over/Under 2.5
        o25_open = parse_price(tg.get("over", {}).get("opening"))
        u25_open = parse_price(tg.get("under", {}).get("opening"))
        o25_last = parse_price(tg.get("over", {}).get("last_seen"))
        u25_last = parse_price(tg.get("under", {}).get("last_seen"))

        # BTTS
        btts_y_open = parse_price(btts.get("yes", {}).get("opening"))
        btts_n_open = parse_price(btts.get("no", {}).get("opening"))
        btts_y_last = parse_price(btts.get("yes", {}).get("last_seen"))
        btts_n_last = parse_price(btts.get("no", {}).get("last_seen"))

        # Corners 9.5
        corn_o_open = parse_price(corn.get("over", {}).get("opening"))
        corn_u_open = parse_price(corn.get("under", {}).get("opening"))
        corn_o_last = parse_price(corn.get("over", {}).get("last_seen"))
        corn_u_last = parse_price(corn.get("under", {}).get("last_seen"))

        # Cards 4.5
        card_o_open = parse_price(card.get("over", {}).get("opening"))
        card_u_open = parse_price(card.get("under", {}).get("opening"))
        card_o_last = parse_price(card.get("over", {}).get("last_seen"))
        card_u_last = parse_price(card.get("under", {}).get("last_seen"))

        # Filter out bookmakers with zero relevant data
        all_prices = [
            h_open, d_open, a_open, h_last, d_last, a_last,
            o25_open, u25_open, o25_last, u25_last,
            btts_y_open, btts_n_open, btts_y_last, btts_n_last,
        ]
        if not any(p is not None for p in all_prices):
            continue

        raw_json = json.dumps(markets, ensure_ascii=False)

        conn.execute(
            """INSERT INTO external_match_odds
               (match_id, provider, provider_match_id, provider_season_id, bookmaker,
                home_open, draw_open, away_open, home_last_seen, draw_last_seen, away_last_seen,
                over_25_open, under_25_open, over_25_last_seen, under_25_last_seen,
                btts_yes_open, btts_no_open, btts_yes_last_seen, btts_no_last_seen,
                corners_over_open, corners_under_open, corners_over_last_seen, corners_under_last_seen,
                cards_over_open, cards_under_open, cards_over_last_seen, cards_under_last_seen,
                raw_markets_json, fetched_at_utc)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(match_id, provider, bookmaker) DO UPDATE SET
                 provider_match_id=excluded.provider_match_id,
                 provider_season_id=excluded.provider_season_id,
                 home_open=excluded.home_open, draw_open=excluded.draw_open, away_open=excluded.away_open,
                 home_last_seen=excluded.home_last_seen, draw_last_seen=excluded.draw_last_seen,
                 away_last_seen=excluded.away_last_seen,
                 over_25_open=excluded.over_25_open, under_25_open=excluded.under_25_open,
                 over_25_last_seen=excluded.over_25_last_seen, under_25_last_seen=excluded.under_25_last_seen,
                 btts_yes_open=excluded.btts_yes_open, btts_no_open=excluded.btts_no_open,
                 btts_yes_last_seen=excluded.btts_yes_last_seen, btts_no_last_seen=excluded.btts_no_last_seen,
                 corners_over_open=excluded.corners_over_open, corners_under_open=excluded.corners_under_open,
                 corners_over_last_seen=excluded.corners_over_last_seen, corners_under_last_seen=excluded.corners_under_last_seen,
                 cards_over_open=excluded.cards_over_open, cards_under_open=excluded.cards_under_open,
                 cards_over_last_seen=excluded.cards_over_last_seen, cards_under_last_seen=excluded.cards_under_last_seen,
                 raw_markets_json=excluded.raw_markets_json, fetched_at_utc=excluded.fetched_at_utc""",
            (
                match_id, PROVIDER, provider_match_id, season_id, bm_name,
                h_open, d_open, a_open, h_last, d_last, a_last,
                o25_open, u25_open, o25_last, u25_last,
                btts_y_open, btts_n_open, btts_y_last, btts_n_last,
                corn_o_open, corn_u_open, corn_o_last, corn_u_last,
                card_o_open, card_u_open, card_o_last, card_u_last,
                raw_json, fetched_at,
            ),
        )
        bm_names.append(bm_name)

    return bm_names


def _pair(group: Dict[str, Any], key: str) -> Tuple[Optional[float], Optional[float]]:
    value = (group or {}).get(key) or {}
    value = value.get("all", value) if isinstance(value, dict) and "all" in value else value
    if not isinstance(value, dict):  # the provider sends {"all": null} when a stat was not recorded
        return None, None
    return value.get("home"), value.get("away")


def team_totals(stats: Dict[str, Any]) -> Dict[str, Any]:
    """Headline totals in the shape of the legacy ``matches`` columns."""
    overview, shots, attack, passes = (stats.get(k) or {} for k in ("overview", "shots", "attack", "passes"))
    corners, fouls = _pair(overview, "corner_kicks"), _pair(overview, "fouls")
    yellow, red = _pair(overview, "yellow_cards"), _pair(overview, "red_cards")
    throws, xg = _pair(passes, "throw_ins"), _pair(overview, "expected_goals")

    def total(pair: Tuple[Optional[float], Optional[float]]) -> Optional[float]:
        return None if pair[0] is None or pair[1] is None else pair[0] + pair[1]

    return {
        "home_won_corners": corners[0], "away_won_corners": corners[1], "total_corners": total(corners),
        "home_total_throws": throws[0], "away_total_throws": throws[1], "total_throws": total(throws),
        "total_shots": total(_pair(overview, "total_shots")),
        "total_shots_ontarget": total(_pair(overview, "shots_on_target")),
        "total_saves": total(_pair(overview, "goalkeeper_saves")),
        "home_total_yel_card": yellow[0], "away_total_yel_card": yellow[1], "total_yellow_cards": total(yellow),
        "home_total_red_card": red[0], "away_total_red_card": red[1], "total_red_cards": total(red),
        "total_cards": None if total(yellow) is None or total(red) is None else total(yellow) + total(red),
        "total_fouls": total(fouls),
        "home_xg": xg[0], "away_xg": xg[1], "total_xg": total(xg),
    }


def apply_stats(conn: sqlite3.Connection, match_id: int, api: Dict[str, Any], season_id: str, stats: Dict[str, Any]) -> None:
    totals = {k: v for k, v in team_totals(stats).items() if v is not None}
    if totals:
        assignments = ", ".join(f"{col} = ?" for col in totals)
        conn.execute(f"UPDATE matches SET {assignments} WHERE match_id = ?", (*totals.values(), match_id))
    if totals.get("home_xg") is not None and totals.get("away_xg") is not None:
        conn.execute(
            "INSERT OR REPLACE INTO external_match_xg (match_id, provider, provider_match_id, provider_season_id, home_xg, away_xg, xg_quality, fetched_at_utc) VALUES (?,?,?,?,?,?,?,?)",
            (match_id, PROVIDER, api["id"], season_id, totals["home_xg"], totals["away_xg"], api.get("xg_quality"), datetime.now(timezone.utc).isoformat(timespec="seconds")),
        )
