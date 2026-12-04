#!/usr/bin/env python3
"""
Total Shots Prediction Model (Regularized Regression & Count Probabilities)
Predicts total match shots (toplam sut) and probabilities for Over 22.5 / 24.5 / 26.5 shots.
Uses strictly curated pre-game features (rolling shots for/against, penalty-area entries,
opponent-box touches) validated via 6-season zero-leakage ablation (2020/21-2025/26).
Evaluated with Time-Series Split + nested outer-season gate and refitted on 100% data.
"""

import logging
from typing import Any, Dict

from src.config import FEATURES_PATH, MODELS_DIR, configure_logging
from src.models.count_model import CountModelSpec, train_count_model

logger = logging.getLogger("train_shots")

CURATED_FEATURES = [
    "home_shots_for_roll_5",
    "home_shots_for_roll_10",
    "home_shots_for_ewma_02",
    "home_shots_against_roll_5",
    "home_shots_against_roll_10",
    "home_shots_against_ewma_02",
    "away_shots_for_roll_5",
    "away_shots_for_roll_10",
    "away_shots_for_ewma_02",
    "away_shots_against_roll_5",
    "away_shots_against_roll_10",
    "away_shots_against_ewma_02",
    "home_pa_entries_for_roll_10",
    "home_pa_entries_against_roll_10",
    "away_pa_entries_for_roll_10",
    "away_pa_entries_against_roll_10",
    "home_touches_in_opp_box_roll_10",
    "away_touches_in_opp_box_roll_10",
]

SHOTS_MODEL_SPEC = CountModelSpec(
    name="Shots",
    label="Shots",
    target_col="total_shots",
    artifact_filename="shots_model_v1.joblib",
    features=tuple(CURATED_FEATURES),
    thresholds=(22, 24, 26),
    primary_threshold=24,
    ridge_alphas=(10.0, 50.0, 100.0, 250.0, 500.0),
    include_elastic=False,
    lgbm_params={"learning_rate": 0.02, "n_estimators": 60},
)


def train_shots_model(
    data_path: str = str(FEATURES_PATH),
    model_output_dir: str = str(MODELS_DIR),
) -> Dict[str, Any]:
    return train_count_model(SHOTS_MODEL_SPEC, data_path, model_output_dir, logger)


if __name__ == "__main__":
    configure_logging()
    train_shots_model()
