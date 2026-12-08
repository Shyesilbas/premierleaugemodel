#!/usr/bin/env python3
"""Walk-forward models of a national league: what a finished match is served with on the match page.

Usage: python3 -m src.models.train_league_walk_forward --competition <league_key> [--no-save]

The production models are fitted on every played match, so their prediction of a finished match is in-sample. A finished
match is served instead from the walk-forward model of its season, fitted only on the played matches of the unlocked seasons
before it (the same rule as the evaluation in ``train_league_model``):

* 1X2: ``fit_outcome`` (candidate chosen by chronological CV, temperature/bias calibrator from out-of-fold predictions) on the
  production feature list, and the Elo baseline; which of the two is served follows the production decision;
* goals: the Premier League goal model on the Premier League feature definitions, its feature set and penalty chosen again by
  ``select_blend_config`` on the fold; the per-market gates follow the production artifact, the base rates are the fold's;
* counts: the production count pipeline refitted on the fold (a ``training_mean`` model becomes the fold's mean), its NB2
  dispersion estimated on the fold.

The first stored season has no earlier season and gets no walk-forward model (no prediction is served for its matches).
Seeds are those of the production trainers. Reads: data/football.db and ``models/production/<key>/`` (the production
artifacts). Writes: ``models/production/<key>/walk_forward_v1.joblib``.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List

import joblib
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from src.competitions.registry import get_competition
from src.config import LOCKED_SEASONS, competition_paths, configure_logging
from src.db.database import get_db
from src.features.build_league_features import build_league_features, load_league_matches, load_player_lines
from src.features.build_league_pl_features import build_parity_features
from src.models.model_utils import estimate_count_dispersion
from src.models.train_cards import CARDS_MODEL_SPEC
from src.models.train_corners import CORNER_MODEL_SPEC
from src.models.train_offsides import OFFSIDES_MODEL_SPEC
from src.models.train_saves import SAVES_MODEL_SPEC
from src.models.train_goals import blend_model, goal_feature_sets, select_blend_config
from src.models.train_league_model import fit_outcome, goal_base_rates, outcome_label

logger = logging.getLogger("train_league_walk_forward")
ARTIFACT = "walk_forward_v1.joblib"
COUNT_SPECS = (CORNER_MODEL_SPEC, CARDS_MODEL_SPEC, SAVES_MODEL_SPEC, OFFSIDES_MODEL_SPEC)


def fold_seasons(seasons: List[str]) -> List[str]:
    """Seasons that have at least one earlier unlocked season to train on."""
    ordered = sorted(seasons)
    return [s for s in ordered if any(earlier < s and earlier not in LOCKED_SEASONS for earlier in ordered)]


def fold_rows(table: pd.DataFrame, season: str) -> pd.DataFrame:
    """Played matches of the unlocked seasons before ``season``."""
    played = table["home_score"].notna() & table["away_score"].notna()
    return table[played & (table["season"] < season) & ~table["season"].isin(LOCKED_SEASONS)].reset_index(drop=True)


def fit_count(production: Dict[str, Any], target: str, train: pd.DataFrame) -> Dict[str, Any]:
    """The production count pipeline refitted on ``train`` (rows with a recorded ``target``), dispersion from the fold."""
    features = list(production.get("feature_names") or production.get("feature_cols") or [])
    rows = train[train[target].notna()] if target in train else train.iloc[0:0]
    if len(rows) < 20:
        return {}
    model = clone(production["model"]).fit(rows[features], rows[target])
    fitted = model.predict(rows[features])
    return {**production, "model": model, "baseline_mean": float(rows[target].mean()),
            "count_dispersion_alpha": float(estimate_count_dispersion(rows[target], fitted)), "fold_matches": int(len(rows))}


def train_folds(competition: str) -> Dict[str, Any]:
    comp = get_competition(competition)
    paths = competition_paths(comp.key)
    production = joblib.load(paths.models / "outcome_models_v1.joblib")
    goals_production = joblib.load(paths.models / "goals_models_v1.joblib") if (paths.models / "goals_models_v1.joblib").exists() else None
    counts_production = {spec.artifact_filename: (joblib.load(paths.models / spec.artifact_filename), spec.target_col)
                         for spec in COUNT_SPECS if (paths.models / spec.artifact_filename).exists()}
    conn = get_db()
    try:
        matches, lines = load_league_matches(conn, comp.id), load_player_lines(conn, comp.id)
    finally:
        conn.close()
    frame = build_league_features(matches)
    parity = build_parity_features(matches, lines)
    columns = production["feature_names"]
    seasons: Dict[str, Any] = {}
    for season in fold_seasons(frame["season"].unique().tolist()):
        train = fold_rows(frame, season)
        model, calibrator, name, _ = fit_outcome(train, columns)
        y = outcome_label(train)
        elo = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=2000)).fit(train[production["elo_columns"]], y)
        entry: Dict[str, Any] = {"model_1x2": model, "calibrator": calibrator, "elo_baseline": elo, "selected_model": name,
                                 "training_matches": int(len(train)), "trained_seasons": sorted(train["season"].unique().tolist()),
                                 "base_rates": goal_base_rates(train)}
        parity_train = fold_rows(parity, season)
        if goals_production is not None:
            sets = {k: [c for c in v if parity_train[c].nunique() > 1] for k, v in goal_feature_sets(list(parity_train.columns)).items()}
            chosen = select_blend_config(parity_train, sets)
            features = sets[chosen["feature_set"]]
            entry["goals"] = {**{k: v for k, v in goals_production.items() if k not in ("model", "feature_names", "chosen", "base_rates")},
                              "model": blend_model(features, chosen).fit(parity_train), "feature_names": features, "chosen": chosen,
                              "base_rates": goal_base_rates(parity_train)}
        entry["counts"] = {file: fitted for file, (artifact, target) in counts_production.items() if (fitted := fit_count(artifact, target, parity_train))}
        seasons[season] = entry
        logger.info("%s %s: trained on %d matches (%s), 1X2 %s, %d count models", comp.key, season, len(train),
                    ", ".join(entry["trained_seasons"]), name, len(entry["counts"]))
    return {"competition": comp.key, "seasons": seasons, "feature_names": columns, "decision": production["decision"],
            "elo_columns": production["elo_columns"], "rho": production["rho"], "trained_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "rule": "a finished match is served from the model of its season, fitted on the played matches of the unlocked seasons before it"}


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--competition", required=True, help="competition key from config/competitions.yaml (a domestic league with a model)")
    parser.add_argument("--no-save", action="store_true", help="fit and print the folds, write no artifact")
    args = parser.parse_args()
    artifact = train_folds(args.competition)
    if not args.no_save:
        target = competition_paths(artifact["competition"]).models / ARTIFACT
        joblib.dump(artifact, target)
        logger.info("Artifact: %s", target)
    print(json.dumps({s: {"trained_seasons": e["trained_seasons"], "training_matches": e["training_matches"], "selected_model": e["selected_model"],
                          "goals": (e.get("goals") or {}).get("chosen"), "counts": sorted(e["counts"])}
                      for s, e in artifact["seasons"].items()}, indent=2, default=float))


if __name__ == "__main__":
    main()
