"""Model tracking page of a national league with a model, in the response shape of the Premier League audit (``model_audit``).

Every finished match of the season is scored with the prediction the match page serves for it:

* ``prospective``: a forecast frozen before kickoff in the league's forecast log (``prospective_1x2_benchmark``), when one exists;
* ``walk_forward``: otherwise the walk-forward prediction (``compute_league_prediction`` on a finished match: models fitted only
  on the seasons before the match's season), so no finished match is scored by a model that saw it.

Unplayed matches of the current and next week carry the production prediction (``upcoming``). The first stored season has no
walk-forward model, so its finished matches are not scored. The benchmark suite (base rate and Elo fitted on earlier seasons,
paired bootstrap, market when odds exist), calibration bands and rolling accuracy are the Premier League's own helpers.
Nothing is written to the database; the result is kept in memory per database state, model files and forecast log.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from src.analytics.model_audit import (
    _compute_benchmark_suite,
    _compute_calibration_bands,
    _compute_rolling_accuracy,
    _compute_subset_summary,
    _load_prospective_forecasts,
    _load_prospective_scorecard,
)
from src.analytics.prospective_1x2_benchmark import targets
from src.competitions.registry import get_competition
from src.config import competition_paths
from src.db.database import get_db

logger = logging.getLogger(__name__)
_LOCK = threading.Lock()  # concurrent requests for the same audit wait for one computation instead of repeating it
EMPTY_BACKTEST = {"o25_reliability": None, "goal_outer_seasons": [], "x12_season_holdouts": []}


def _odds(match_ids: List[int]) -> Dict[int, Dict[str, Any]]:
    """Closing odds of the matches, preferring Bet365, then Pinnacle, then any bookmaker (as the Premier League audit)."""
    if not match_ids:
        return {}
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT match_id, bookmaker, home_last_seen, draw_last_seen, away_last_seen, over_25_last_seen, under_25_last_seen, "
            f"btts_yes_last_seen, btts_no_last_seen FROM external_match_odds WHERE match_id IN ({','.join('?' * len(match_ids))})",
            match_ids,
        ).fetchall()
    finally:
        conn.close()
    by_match: Dict[int, Dict[str, Dict[str, Any]]] = {}
    for r in rows:
        by_match.setdefault(int(r["match_id"]), {})[r["bookmaker"]] = dict(r)
    chosen: Dict[int, Dict[str, Any]] = {}
    for mid, books in by_match.items():
        primary = books.get("Bet365") or books.get("Pinnacle") or next(iter(books.values()))
        merged = {k: primary.get(k) or next((b.get(k) for b in books.values() if b.get(k)), None) for k in primary}
        chosen[mid] = merged
    return chosen


def _item(row: pd.Series, prediction: Dict[str, Any], frozen: Optional[Dict[str, Any]], odds: Dict[str, Any]) -> Tuple[Dict[str, Any], np.ndarray]:
    played = pd.notna(row["home_score"])
    outcome, goals = prediction["outcome"], prediction["goals"]
    probs = np.array([outcome["home_win_pct"], outcome["draw_pct"], outcome["away_win_pct"]], dtype=float) / 100.0
    p_over25, p_btts = float(goals["lines"]["2.5"]["over_pct"]), float(goals["btts_pct"])
    if frozen is not None:
        probs = np.asarray(frozen["probabilities"], dtype=float)
        markets = frozen.get("goal_markets") or {}
        if (markets.get("over_2.5") or {}).get("probability") is not None:
            p_over25 = float(markets["over_2.5"]["probability"]) * 100.0
        if (markets.get("btts") or {}).get("probability") is not None:
            p_btts = float(markets["btts"]["probability"]) * 100.0
    probs = probs / probs.sum()
    p_home, p_draw, p_away = (round(float(v) * 100.0, 1) for v in probs)
    winner = "home" if p_home >= max(p_draw, p_away) else ("away" if p_away >= max(p_home, p_draw) else "draw")
    h_name, a_name = str(row["home_name"]), str(row["away_name"])
    name = h_name if winner == "home" else (a_name if winner == "away" else "Beraberlik")
    top, balanced = max(p_home, p_draw, p_away), bool(max(p_home, p_draw, p_away) < 40.0 or abs(p_home - p_away) < 5.0)
    tier, label = ("high", f"{name} (Net Favori)") if top >= 50.0 else (("balanced", f"{name} (Dengeli / Yakın)") if balanced else ("medium", f"{name} Favori"))
    h_score = int(row["home_score"]) if played else None
    a_score = int(row["away_score"]) if played else None
    actual = None if not played else ("home" if h_score > a_score else ("away" if a_score > h_score else "draw"))

    def count(market: str, column: str) -> Tuple[Optional[float], Optional[float], Optional[float]]:
        block = prediction.get(market) or {}
        expected = block.get("expected_total")
        value = row.get(column)
        actual_value = float(value) if played and value is not None and pd.notna(value) else None
        error = round(abs(actual_value - expected), 1) if actual_value is not None and expected is not None else None
        return expected, actual_value, error

    exp_corners, act_corners, corner_err = count("corners", "total_corners")
    exp_cards, act_cards, card_err = count("cards", "total_cards")
    edge_side, best_edge = None, 0.0
    for side, pct, key in (("home", p_home, "home_last_seen"), ("away", p_away, "away_last_seen"), ("draw", p_draw, "draw_last_seen")):
        price = odds.get(key)
        if price and price > 1.0 and pct - 100.0 / price > best_edge:
            edge_side, best_edge = side, pct - 100.0 / price
    basis = prediction.get("prediction_basis") or {}
    evaluation = "prospective" if frozen is not None and played else ("walk_forward" if played else "upcoming")
    item = {
        "match_id": int(row["match_id"]), "gameweek": int(row["gameweek"]) if pd.notna(row.get("gameweek")) else 0,
        "match_date": pd.Timestamp(row["kickoff"]).strftime("%Y-%m-%d"), "home_id": int(row["home_id"]), "away_id": int(row["away_id"]),
        "home_name": h_name, "away_name": a_name, "status": "COMPLETED" if played else "UPCOMING", "is_played": bool(played),
        "evaluation_type": evaluation, "trained_seasons": basis.get("trained_seasons") if evaluation == "walk_forward" else None,
        "artifact_sha256": str(frozen.get("artifact_sha256") or "")[:12] or None if frozen is not None else None,
        "score": f"{h_score} - {a_score}" if played else None, "home_score": h_score, "away_score": a_score, "actual_result": actual,
        "actual_corners": act_corners, "actual_cards": act_cards, "prob_home": p_home, "prob_draw": p_draw, "prob_away": p_away,
        "predicted_winner": winner, "favorite_label": label, "favorite_name": name, "confidence_tier": tier, "is_balanced": balanced,
        "hit_1x2": bool(winner == actual) if played else None, "expected_goals": goals.get("expected_goals"),
        "prob_over_25": round(p_over25, 1), "hit_over_25": bool((p_over25 >= 50.0) == (h_score + a_score > 2.5)) if played else None,
        "prob_btts": round(p_btts, 1), "btts_threshold": 50.0,
        "hit_btts": bool((p_btts >= 50.0) == (h_score > 0 and a_score > 0)) if played else None,
        "expected_corners": exp_corners, "corner_error": corner_err, "expected_cards": exp_cards, "card_error": card_err,
        "market_home_odds": odds.get("home_last_seen"), "market_draw_odds": odds.get("draw_last_seen"), "market_away_odds": odds.get("away_last_seen"),
        "market_over_25_odds": odds.get("over_25_last_seen"), "market_under_25_odds": odds.get("under_25_last_seen"),
        "market_btts_odds": odds.get("btts_yes_last_seen"), "market_btts_no_odds": odds.get("btts_no_last_seen"),
        "bookmaker": odds.get("bookmaker", "Piyasa"), "highest_edge_side": edge_side if best_edge >= 3.0 else None,
        "edge_pct": round(best_edge, 1) if best_edge >= 3.0 else 0.0, "is_value_bet": bool(best_edge >= 5.0),
    }
    return item, probs


def upcoming_rows(matches: pd.DataFrame, now: pd.Timestamp, window_days: int = 7) -> pd.Series:
    """Unplayed matches the page lists as pending: those of the current and the next week, and any kicking off within a week.

    The current week is the first one whose middle kickoff has not passed by more than three days. A round's number does not
    order it in time: a match brought forward (La Liga plays two matches of week 23 in December) or postponed (week 8 in
    December) leaves its week's number among the played or unplayed ones, so the highest played week is not the current one.
    """
    unplayed = matches["home_score"].isna()
    middle = matches.groupby("gameweek")["kickoff"].median()
    open_weeks = sorted(int(gw) for gw in matches.loc[unplayed, "gameweek"].unique() if middle[gw] >= now - pd.Timedelta(days=3))
    weeks = open_weeks[:2]
    soon = unplayed & (matches["kickoff"] >= now - pd.Timedelta(days=1)) & (matches["kickoff"] <= now + pd.Timedelta(days=window_days))
    return unplayed & (matches["gameweek"].isin(weeks) | soon)


def _gameweek_rows(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    weeks: Dict[int, List[Dict[str, Any]]] = {}
    for m in items:
        weeks.setdefault(m["gameweek"], []).append(m)
    rows = []
    for gw, ms in sorted(weeks.items()):
        played = [m for m in ms if m["is_played"]]
        n = len(played)
        corner = [m["corner_error"] for m in played if m["corner_error"] is not None]
        card = [m["card_error"] for m in played if m["card_error"] is not None]
        rows.append({"gameweek": gw, "matches_count": n, "upcoming_count": len(ms) - n,
                     "hit_rate_1x2_pct": round(sum(bool(m["hit_1x2"]) for m in played) / n * 100, 1) if n else None,
                     "hit_rate_over_25_pct": round(sum(bool(m["hit_over_25"]) for m in played) / n * 100, 1) if n else None,
                     "hit_rate_btts_pct": round(sum(bool(m["hit_btts"]) for m in played) / n * 100, 1) if n else None,
                     "corner_mae": round(float(np.mean(corner)), 2) if corner else None,
                     "card_mae": round(float(np.mean(card)), 2) if card else None})
    return rows


@lru_cache(maxsize=8)
def _audit(competition_key: str, season: str, stamp: Tuple[Any, ...]) -> Dict[str, Any]:
    from src.api.league_prediction import _stamp, _table, compute_league_prediction

    comp = get_competition(competition_key)
    paths = competition_paths(comp.key)
    log_path = paths.processed / "1x2_forecast_log.jsonl"
    table = _table(comp.id, _stamp())
    matches = table[table["season"] == season].sort_values(["gameweek", "kickoff"])
    played_mask = matches["home_score"].notna()
    upcoming = upcoming_rows(matches, pd.Timestamp(datetime.now(timezone.utc).replace(tzinfo=None)))
    matches = matches[played_mask | upcoming]
    frozen = _load_prospective_forecasts(season, log_path)
    odds = _odds([int(m) for m in matches["match_id"]])
    items: List[Dict[str, Any]] = []
    raw: Dict[int, np.ndarray] = {}
    for _, row in matches.iterrows():
        mid = int(row["match_id"])
        try:
            prediction = compute_league_prediction(int(row["home_id"]), int(row["away_id"]), mid, comp.key)
        except LookupError:  # a finished match of the first stored season: no model trained without it
            continue
        item, probs = _item(row, prediction, frozen.get(mid), odds.get(mid, {}))
        items.append(item)
        raw[mid] = probs
    played = [m for m in items if m["is_played"]]
    prospective = [m for m in played if m["evaluation_type"] == "prospective"]
    walk_forward = [m for m in played if m["evaluation_type"] == "walk_forward"]
    scope = ("hybrid_walk_forward" if prospective and walk_forward else "prospective" if prospective
             else "walk_forward" if walk_forward else "upcoming_only")
    combined = _compute_subset_summary(played, raw)
    benchmark_table = table.assign(is_played=table["home_score"].notna())
    overall = {
        "total_audited_matches": len(played), "upcoming_predicted_matches": len(items) - len(played), "evaluation_scope": scope,
        "prospective_matches_count": len(prospective), "walk_forward_matches_count": len(walk_forward), "in_sample_backfill_matches_count": 0,
        **{k: combined[k] for k in ("hit_rate_1x2_pct", "hits_1x2", "home_baseline_accuracy", "log_loss", "brier", "rps", "hit_rate_over_25_pct",
                                    "hits_over_25", "hit_rate_btts_pct", "hits_btts", "corner_mae", "card_mae", "high_confidence_count",
                                    "high_confidence_hit_rate", "balanced_count", "value_bets_count")},
        "prospective_metrics": _compute_subset_summary(prospective, raw),
        "walk_forward_metrics": _compute_subset_summary(walk_forward, raw),
        "in_sample_backfill_metrics": _compute_subset_summary([], raw),
    }
    return {
        "season": season, "competition_id": comp.id, "model_available": True, "overall": overall, "gameweeks": _gameweek_rows(items),
        "matches": items, "benchmark": _compute_benchmark_suite(benchmark_table, season, played, raw, scope),
        "calibration_bands": _compute_calibration_bands(played), "rolling_accuracy": _compute_rolling_accuracy(played),
        "prospective_scorecard": _load_prospective_scorecard(paths.models, log_path, targets(comp.key).scorecard),
        "backtest_calibration": EMPTY_BACKTEST, "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def run_league_model_audit(competition_key: str, season: str) -> Dict[str, Any]:
    """The audit of ``season``, recomputed when the database, the league's model files or its forecast log change."""
    from src.api.league_prediction import _stamp

    paths = competition_paths(competition_key)
    files = sorted(paths.models.glob("*.joblib")) + [paths.processed / "1x2_forecast_log.jsonl"]
    stamp = (_stamp(), tuple((f.name, f.stat().st_mtime_ns) for f in files if f.exists()))
    with _LOCK:
        return _audit(competition_key, season, stamp)
