"""Prospective forecast log of a league: where it lives, and that scoring counts only forecasts made before kickoff."""

import json

import numpy as np
import pandas as pd
import pytest

from src.analytics import prospective_1x2_benchmark as bench


def row(match_id, made_at, probabilities, artifact="a" * 64, over25=0.6):
    return {"match_id": match_id, "season": "2026_27", "home_id": 1, "away_id": 2, "home_name": "H", "away_name": "A",
            "kickoff_utc": "2026-10-26T20:00:00+00:00", "prediction_made_at_utc": made_at, "artifact_sha256": artifact,
            "goal_artifact_sha256": artifact, "class_order": ["home", "draw", "away"], "probabilities": probabilities,
            "goal_markets": {"over_2.5": {"probability": over25, "source": "model", "baseline_probability": 0.5}}}


def test_a_league_has_its_own_log_scorecard_and_artifact_paths():
    league, premier = bench.targets("sample_league"), bench.targets("premier_league")
    assert "sample_league" in str(league.forecast_log) and "sample_league" in str(league.model) and league.scorecard.name == "prospective_1x2_scorecard_sample_league.json"
    assert premier.forecast_log == bench.FORECAST_LOG and premier.scorecard == bench.SCORECARD_PATH
    assert league.forecast_log != premier.forecast_log and league.model != premier.model


def test_scoring_uses_only_forecasts_made_before_kickoff_and_the_latest_of_them(tmp_path, monkeypatch):
    log = tmp_path / "log.jsonl"
    rows = [row(7, "2026-10-20T10:00:00+00:00", [0.2, 0.3, 0.5]),  # superseded by the later forecast
            row(7, "2026-10-25T10:00:00+00:00", [0.6, 0.25, 0.15]),  # the one that counts: home win happened
            row(7, "2026-10-26T21:00:00+00:00", [0.99, 0.005, 0.005]),  # after kickoff: ignored
            row(8, "2026-10-26T21:00:00+00:00", [0.9, 0.05, 0.05])]  # only a post-kickoff forecast: match not scored
    log.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    target = bench.Targets("sample_league", tmp_path / "m.joblib", tmp_path / "g.joblib", log, tmp_path / "scorecard.json")
    monkeypatch.setattr(bench, "targets", lambda competition="premier_league": target)
    monkeypatch.setattr(bench, "_league_results", lambda key: pd.DataFrame({"match_id": [7, 8], "home_score": [2, 1], "away_score": [0, 1]}))
    result = bench.score("sample_league")
    group = result["groups"][0]
    assert group["matches"] == 1 and group["log_loss"] == pytest.approx(-np.log(0.6), abs=1e-4)
    goals = result["goal_market_groups"][0]["markets"]["over_2.5"]
    assert goals["matches"] == 1 and goals["log_loss"] == pytest.approx(-np.log(0.4), abs=1e-4)  # 2-0 stays under 2.5 goals, so an over forecast of 0.6 pays -ln(0.4)
    assert json.loads(target.scorecard.read_text(encoding="utf-8"))["groups"][0]["matches"] == 1


def test_snapshot_passes_match_id_respects_horizon_hours_and_upgrades_on_confirmed_xi(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from src.api import state
    from src.api.routes import predict as predict_mod

    now = datetime.now(timezone.utc)
    ko_soon_ms = int((now + timedelta(minutes=45)).timestamp() * 1000)
    ko_later_ms = int((now + timedelta(hours=5)).timestamp() * 1000)

    df = pd.DataFrame([
        {"match_id": 101, "season": "2026_27", "home_id": 1, "away_id": 2, "home_name": "A", "away_name": "B", "is_played": False, "kickoff_millis": ko_soon_ms},
        {"match_id": 102, "season": "2026_27", "home_id": 3, "away_id": 4, "home_name": "C", "away_name": "D", "is_played": False, "kickoff_millis": ko_later_ms},
    ])
    fake_feat = tmp_path / "features.parquet"
    fake_model = tmp_path / "outcome.joblib"
    fake_goals = tmp_path / "goals.joblib"
    fake_log = tmp_path / "log.jsonl"
    fake_feat.write_bytes(b"feat")
    fake_model.write_bytes(b"outcome-bytes")
    fake_goals.write_bytes(b"goals-bytes")

    monkeypatch.setattr(bench, "FEATURES_PATH", fake_feat)
    monkeypatch.setattr(bench, "MODEL_PATH", fake_model)
    monkeypatch.setattr(bench, "GOALS_MODEL_PATH", fake_goals)
    monkeypatch.setattr(bench, "FORECAST_LOG", fake_log)
    monkeypatch.setattr(state, "df_features", df)
    monkeypatch.setattr(state, "goals_artifact", {"base_rates": {"over_2.5": 0.55}})

    seen_match_ids = []
    official_flag = {"value": False}

    def fake_predict(home_id, away_id, season=None, match_id=None):
        seen_match_ids.append(match_id)
        return {
            "outcome": {"home_win_pct": 50.0, "draw_pct": 25.0, "away_win_pct": 25.0},
            "goals": {"over_2.5": {"pct": 58.0, "source": "model"}},
            "lineup_analysis": {"is_official": official_flag["value"]},
        }

    monkeypatch.setattr(predict_mod, "predict_match", fake_predict)

    # 1. With only_confirmed_lineups=True before XIs drop: 0 saved, only match 101 inspected (102 outside 1.5h)
    assert bench.snapshot(horizon_hours=1.5, only_confirmed_lineups=True) == 0
    assert seen_match_ids == [101]

    # 2. Save unconfirmed earlier in the day
    assert bench.snapshot(horizon_hours=1.5, only_confirmed_lineups=False) == 1
    rows = bench._read_forecast_log(fake_log)
    assert len(rows) == 1 and rows[0]["lineup_confirmed"] is False

    # 3. Official XIs drop later the same day -> upgrades with a new confirmed row
    official_flag["value"] = True
    assert bench.snapshot(horizon_hours=1.5, only_confirmed_lineups=True) == 1
    rows = bench._read_forecast_log(fake_log)
    assert len(rows) == 2 and rows[-1]["lineup_confirmed"] is True

    # 4. Re-running after confirmed row exists -> idempotent (0 duplicates)
    assert bench.snapshot(horizon_hours=1.5, only_confirmed_lineups=True) == 0



def test_a_league_snapshot_with_no_match_in_the_horizon_saves_nothing(tmp_path, monkeypatch):
    from dataclasses import replace

    from src.api import league_prediction

    model = tmp_path / "outcome_models_v1.joblib"
    model.write_bytes(b"artifact")
    table = pd.DataFrame({"match_id": [1, 2], "season": ["2026_27"] * 2, "home_id": [10, 11], "away_id": [12, 13], "home_score": [np.nan] * 2,
                          "kickoff": pd.to_datetime(["2030-01-01 15:00", "2030-01-02 15:00"])})
    monkeypatch.setattr(league_prediction, "artifact_for", lambda key: {"base_rates": {}})
    monkeypatch.setattr(league_prediction, "_stamp", lambda: (0, 0))
    monkeypatch.setattr(league_prediction, "_table", lambda competition_id, stamp: table)
    monkeypatch.setattr(league_prediction, "compute_league_prediction", lambda *a, **k: pytest.fail("no match is in the horizon"))
    target = replace(bench.targets("bundesliga"), model=model, goals_model=tmp_path / "missing.joblib", forecast_log=tmp_path / "log.jsonl")
    # an empty horizon once produced rows of NaN (a Series assigned to an empty frame adopts its index) and crashed on int(NaT)
    assert bench._snapshot_league(0, target, horizon_hours=1.0) == 0
