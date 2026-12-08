"""Pre-match prediction for a national league (TheStatsAPI or the official league feed), in the response shape of the Premier League predictor.

The features of every match, played or not, come from ``build_league_features`` (the same function that built the
training table), so a prediction for an upcoming match uses exactly what the model was trained on. What is served depends
on the walk-forward gate stored in the artifact: the fitted model, or - when the model was not shown to beat the Elo
baseline - the Elo baseline, labelled as a baseline. Count markets (corners, cards, offsides, saves) come from the count models of
``train_league_counts`` through the Premier League's own ``predict_count_market``; a market whose model did not pass the
skill gate (or has no artifact) is the training mean (or the league running average) and is labelled ``baseline``.

A finished match is not served from the production models (they were fitted on it): it is served from the walk-forward models of
its season (``train_league_walk_forward``), fitted only on the played matches of the seasons before it, with the production gate
decisions. A finished match of a season with no walk-forward model (the first stored season) has no prediction (``LookupError``).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Dict, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from scipy.stats import poisson

from src.api.prediction_service import predict_count_market, regression_model_skill
from src.competitions.registry import get_competition
from src.config import DB_PATH, competition_paths
from src.models.dixon_coles import align_to_outcome_probs, expected_goals, matrix_from_lambdas
from src.db.database import get_db
from src.features.build_league_features import build_league_features, load_league_matches, load_player_lines
from src.features.build_league_pl_features import build_parity_features
from src.models.model_utils import apply_probability_calibrator
from src.models.train_match_outcome import ordered_probabilities

LABELS = [0, 1, 2]
MAX_GOALS = 12
COUNT_PRIORS = {"corners": 9.8, "cards": 4.2, "saves": 7.0, "shots": 24.0, "offsides": 3.5}
COUNT_COLUMNS = {"corners": "total_corners", "cards": "total_cards", "saves": "total_saves", "shots": "total_shots"}
LINES = {"corners": (8.5, 9.5, 10.5), "cards": (3.5, 4.5, 5.5), "offsides": (2.5, 3.5, 4.5)}
# market -> (artifact file, share stem for the home/away split, clip range, thresholds whose over probabilities are served)
COUNT_MODELS = {"corners": ("corner_model_v1.joblib", "corners_for", 0.0, 40.0, (8, 9, 10)),
                "cards": ("cards_model_v1.joblib", "cards_for", 0.0, 20.0, (3, 4, 5)),
                "saves": ("saves_model_v1.joblib", "saves", 0.0, 25.0, ()),
                "offsides": ("offside_model_v1.joblib", "offsides_for", 0.0, 20.0, (2, 3, 4))}
BASELINE_NOTE = "Model, Elo temelli referans olasılıklarından ayırt edilemedi; Elo temelli referans gösteriliyor."


def _stamp() -> Tuple[int, int]:
    wal = DB_PATH.with_name(DB_PATH.name + "-wal")
    return DB_PATH.stat().st_mtime_ns, wal.stat().st_mtime_ns if wal.exists() else 0


@lru_cache(maxsize=4)
def _table(competition_id: int, stamp: Tuple[int, int]) -> pd.DataFrame:
    conn = get_db()
    try:
        return build_league_features(load_league_matches(conn, competition_id))
    finally:
        conn.close()


@lru_cache(maxsize=4)  # one per national league with a model
def _parity_table(competition_id: int, stamp: Tuple[int, int]) -> pd.DataFrame:
    """Feature table with the Premier League's definitions; the count models were trained on its columns (takes about half a minute)."""
    conn = get_db()
    try:
        return build_parity_features(load_league_matches(conn, competition_id), load_player_lines(conn, competition_id))
    finally:
        conn.close()


@lru_cache(maxsize=4)
def _artifact(path: str, mtime: float) -> Dict[str, Any]:
    return joblib.load(path)


def goals_artifact_for(competition_key: str) -> Optional[Dict[str, Any]]:
    path = competition_paths(competition_key).models / "goals_models_v1.joblib"
    return _artifact(str(path), path.stat().st_mtime) if path.exists() else None


def count_artifact_for(competition_key: str, market: str) -> Optional[Dict[str, Any]]:
    path = competition_paths(competition_key).models / COUNT_MODELS[market][0]
    return _artifact(str(path), path.stat().st_mtime) if path.exists() else None


def walk_forward_for(competition_key: str) -> Optional[Dict[str, Any]]:
    path = competition_paths(competition_key).models / "walk_forward_v1.joblib"
    return _artifact(str(path), path.stat().st_mtime) if path.exists() else None


def artifact_for(competition_key: str) -> Optional[Dict[str, Any]]:
    path = competition_paths(competition_key).models / "outcome_models_v1.joblib"
    return _artifact(str(path), path.stat().st_mtime) if path.exists() else None


def _running_mean(history: pd.DataFrame, name: str) -> float:
    values = _totals(history, name)
    prior = COUNT_PRIORS[name]
    return float((values.sum() + prior * 10.0) / (len(values) + 10.0))


def _totals(history: pd.DataFrame, name: str) -> pd.Series:
    """Recorded match totals of a count statistic (both sides summed when the table has no total column)."""
    if name in ("offsides", "shots"):
        return (history[f"home_{name}"] + history[f"away_{name}"]).dropna()
    column = COUNT_COLUMNS.get(name)
    return history[column].dropna() if column in history else pd.Series(dtype=float)


def _recorded(history: pd.DataFrame, name: str) -> bool:
    """Whether the league has any recorded value of a count statistic before this match."""
    return not _totals(history, name).empty


def _count_block(name: str, expected: float, skill: str = "baseline", home_share: float = 0.5,
                 probs: Optional[Dict[int, float]] = None) -> Dict[str, Any]:
    block: Dict[str, Any] = {"model_skill": skill, "expected_total": round(expected, 1),
                             "expected_home": round(expected * home_share, 1), "expected_away": round(expected * (1.0 - home_share), 1)}
    for line in LINES.get(name, ()):
        pct = probs[int(line)] if probs and int(line) in probs else float(1.0 - poisson.cdf(int(line), expected)) * 100.0
        block[f"prob_over_{str(line).replace('.', '_')}_pct"] = round(pct, 1)
    return block


def _count_market(competition_key: str, name: str, rows: pd.DataFrame, history: pd.DataFrame,
                  fold_counts: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """One count market: the model's expectation when an artifact exists, otherwise the league running average.

    ``rows`` is the match's row of the Premier League-definition table (``_parity_table``), the columns the count models were trained on.
    ``fold_counts`` (a finished match) holds the walk-forward count models of its season, keyed by artifact file.
    """
    if not _recorded(history, name):  # the league's feed never records this statistic
        return None
    running = _running_mean(history, name)
    spec = COUNT_MODELS.get(name)
    if spec and fold_counts is not None:
        artifact = fold_counts.get(spec[0])
    else:
        artifact = count_artifact_for(competition_key, name) if spec else None
    if artifact is None:
        return _count_block(name, running)
    _, stem, low, high, thresholds = spec
    expected, probs, _ = predict_count_market(rows, artifact, min_val=low, max_val=high, fallback_total=running, thresholds=thresholds)
    home, away = float(rows[f"home_{stem}_roll_10"].iloc[0]), float(rows[f"away_{stem}_roll_10"].iloc[0])
    share = home / (home + away) if home + away > 0 else 0.5
    return _count_block(name, expected, regression_model_skill(artifact), share, probs)


def compute_league_prediction(home_id: int, away_id: int, match_id: Optional[int], competition_key: str) -> Dict[str, Any]:
    comp = get_competition(competition_key)
    artifact = artifact_for(comp.key)
    if artifact is None:
        raise LookupError(f"No trained model for {comp.key}")
    table = _table(comp.id, _stamp())
    rows = table[table["match_id"] == match_id] if match_id is not None else table.iloc[0:0]
    if rows.empty:
        upcoming = table[table["home_score"].isna() & (table["home_id"] == home_id) & (table["away_id"] == away_id)]
        rows = upcoming.head(1)
    if rows.empty:
        raise LookupError("Match not found")
    row = rows.iloc[0]
    columns = artifact["feature_names"]
    serving = artifact["decision"]["serving"]
    goals_artifact = goals_artifact_for(comp.key)
    fold: Optional[Dict[str, Any]] = None
    basis: Dict[str, Any] = {"kind": "production", "season": row["season"], "trained_seasons": None}
    if pd.notna(row["home_score"]):  # finished: the production models were fitted on this match, serve its season's walk-forward models
        walk_forward = walk_forward_for(comp.key)
        fold = (walk_forward or {}).get("seasons", {}).get(row["season"])
        if fold is None:
            raise LookupError(f"No walk-forward model for {comp.key} {row['season']} (no earlier season to train on)")
        model_1x2, calibrator, elo = fold["model_1x2"], fold["calibrator"], fold["elo_baseline"]
        goals_artifact = {**goals_artifact, **fold["goals"]} if goals_artifact is not None and fold.get("goals") else goals_artifact
        basis = {"kind": "walk_forward", "season": row["season"], "trained_seasons": fold["trained_seasons"],
                 "training_matches": fold["training_matches"]}
    else:
        model_1x2, calibrator, elo = artifact["model_1x2"], artifact["calibrator"], artifact["elo_baseline"]
    if serving == "model":
        outcome = apply_probability_calibrator(ordered_probabilities(model_1x2, rows[columns], LABELS), calibrator)
    else:
        outcome = ordered_probabilities(elo, rows[artifact["elo_columns"]], LABELS)
    p_home, p_draw, p_away = (float(x) for x in outcome[0])

    parity = _parity_table(comp.id, _stamp())
    parity_row = parity[parity["match_id"] == row["match_id"]]
    if goals_artifact is not None:  # the Premier League goal model on Premier League feature definitions, gated per market
        matrix = align_to_outcome_probs(goals_artifact["model"].predict_matrices(parity_row), outcome)[0]
        gates, rates = goals_artifact["skill_gate"], goals_artifact["base_rates"]
    else:  # the fallback: two Poisson models stored with the 1X2 artifact
        lam_fallback_h = float(np.clip(artifact["goals_home"].predict(rows[columns])[0], 0.15, 5.5))
        lam_fallback_a = float(np.clip(artifact["goals_away"].predict(rows[columns])[0], 0.15, 5.5))
        matrix = align_to_outcome_probs(matrix_from_lambdas(np.array([lam_fallback_h]), np.array([lam_fallback_a]), rho=artifact["rho"], max_goals=MAX_GOALS), outcome)[0]
        gates, rates = artifact["decision"].get("goal_markets", {}), artifact.get("base_rates", {})
    lam_h, lam_a = (float(v[0]) for v in expected_goals(matrix[None]))
    totals = np.arange(MAX_GOALS + 1)[:, None] + np.arange(MAX_GOALS + 1)[None, :]

    def served(market: Optional[str], model_value: float) -> Tuple[float, str]:
        """A goal market that did not beat the training base rate serves the base rate, labelled as a baseline."""
        if market in rates and gates.get(market, "model") == "baseline":
            return float(rates[market]) * 100.0, "baseline"
        return model_value, "model"

    def line(threshold: float, over: float, source: str) -> Dict[str, Any]:
        fair = lambda pct: round(100.0 / pct, 2) if pct > 0.5 else None
        return {"over_pct": round(over, 1), "under_pct": round(100.0 - over, 1), "fair_odds_over": fair(over), "fair_odds_under": fair(100.0 - over), "source": source}

    overs: Dict[float, Tuple[float, str]] = {}
    for t in (0.5, 1.5, 2.5, 3.5):
        overs[t] = served(f"over_{str(t).replace('.', '')}" if t > 1 else None, float(matrix[totals > t].sum() * 100.0))
    for lower, upper in ((0.5, 1.5), (1.5, 2.5), (2.5, 3.5)):  # a higher line never exceeds a lower one, whichever source each comes from
        if overs[upper][0] > overs[lower][0]:
            overs[upper] = (overs[lower][0], overs[upper][1])
    lines = {str(t): line(t, *overs[t]) for t in overs}
    btts, btts_source = served("btts", float(matrix[1:, 1:].sum()) * 100.0)
    history = table[table["home_score"].notna() & (table["kickoff"] < row["kickoff"])]
    conn = get_db()
    try:
        info = conn.execute("SELECT home_abbr, home_logo, away_abbr, away_logo, referee_name FROM matches WHERE match_id = ?", (int(row["match_id"]),)).fetchone()
    finally:
        conn.close()
    names = (row["home_name"], row["away_name"])
    favorite = names[0] if p_home >= max(p_draw, p_away) else (names[1] if p_away >= max(p_home, p_draw) else "Beraberlik")
    counts = {name: _count_market(comp.key, name, parity_row, history, fold["counts"] if fold else None) for name in ("corners", "cards", "saves", "shots", "offsides")}
    return {
        "home_team": {"id": int(row["home_id"]), "name": names[0], "abbr": (info["home_abbr"] if info else None) or names[0][:3].upper(), "logo": info["home_logo"] if info else None},
        "away_team": {"id": int(row["away_id"]), "name": names[1], "abbr": (info["away_abbr"] if info else None) or names[1][:3].upper(), "logo": info["away_logo"] if info else None},
        "favorite_label": favorite,
        "competition_id": comp.id,
        "model_engine": ("Lojistik regresyon + sıcaklık kalibrasyonu" if serving == "model" else "Elo farkı + ev sahibi avantajı (referans)"),
        "model_skill": "model" if serving == "model" else "baseline",
        "model_note": None if serving == "model" else BASELINE_NOTE,
        "data_cutoff": pd.Timestamp(row["kickoff"]).isoformat(),
        "prediction_basis": basis,
        "outcome": {"home_win_pct": round(p_home * 100.0, 1), "draw_pct": round(p_draw * 100.0, 1), "away_win_pct": round(p_away * 100.0, 1),
                    "over_2_5_goals_pct": lines["2.5"]["over_pct"],
                    "over_2_5_source": "poisson_dixon_coles" if lines["2.5"]["source"] == "model" else "baseline"},
        "goals": {"expected_goals": round(lam_h + lam_a, 2), "expected_home": round(lam_h, 2), "expected_away": round(lam_a, 2),
                  "primary_line": "2.5", "primary_over_pct": lines["2.5"]["over_pct"], "primary_under_pct": lines["2.5"]["under_pct"],
                  "primary_fair_odds_over": lines["2.5"]["fair_odds_over"], "primary_fair_odds_under": lines["2.5"]["fair_odds_under"],
                  "btts_pct": round(btts, 1), "btts_source": btts_source, "btts_prior_pct": round(float(rates.get("btts", 0.0)) * 100.0, 1) or None,
                  "lines": lines},
        "corners": counts["corners"], "cards": counts["cards"],
        "referee": {"name": (info["referee_name"] if info else None) or "Atanmadı", "avg_cards": round(float(parity_row["referee_avg_cards"].iloc[0]), 1),
                    "avg_fouls": round(float(parity_row["referee_avg_fouls"].iloc[0]), 1)},
        "saves": counts["saves"], "shots": counts["shots"], "offsides": counts["offsides"],
        "lineup_analysis": None,
    }
