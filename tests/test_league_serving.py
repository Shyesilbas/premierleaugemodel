"""Serving of every configured national-league model against the local database and artifacts (skipped when absent); audit page is Premier League only."""

import sqlite3

import pytest

from src.competitions.registry import CompetitionRegistry
from src.config import DB_PATH, competition_paths


def _configured_leagues():
    leagues = []
    for comp in CompetitionRegistry.list_all():
        if comp.type == "domestic_league" and comp.key != "premier_league" and comp.has_model:
            artifact = competition_paths(comp.key).models / "outcome_models_v1.joblib"
            if DB_PATH.exists() and artifact.exists():
                leagues.append((comp, artifact))
    return leagues


LEAGUES = _configured_leagues()
league_params = pytest.mark.parametrize("league", LEAGUES or [pytest.param(None, marks=pytest.mark.skip(reason="No national-league model available locally"))],
                                        ids=lambda league: league[0].key if league else "none")


def upcoming_match(competition_id: int):
    conn = sqlite3.connect(DB_PATH)
    try:
        return conn.execute(
            "SELECT match_id, home_id, away_id FROM matches WHERE competition_id = ? AND status != 'COMPLETED' ORDER BY match_date LIMIT 1",
            (competition_id,),
        ).fetchone()
    finally:
        conn.close()


@league_params
def test_upcoming_match_prediction_is_coherent_and_labelled(league):
    _COMP, ARTIFACT = league
    import joblib

    from src.api.league_prediction import COUNT_MODELS, compute_league_prediction
    from src.api.prediction_service import regression_model_skill

    match_id, home_id, away_id = upcoming_match(_COMP.id)
    result = compute_league_prediction(home_id, away_id, match_id, _COMP.key)
    outcome = result["outcome"]
    assert outcome["home_win_pct"] + outcome["draw_pct"] + outcome["away_win_pct"] == pytest.approx(100.0, abs=0.5)
    lines = result["goals"]["lines"]
    assert lines["1.5"]["over_pct"] >= lines["2.5"]["over_pct"] >= lines["3.5"]["over_pct"]
    assert result["model_skill"] in ("model", "baseline")
    assert result["shots"]["model_skill"] == "baseline"
    goals_artifact = joblib.load(ARTIFACT.with_name("goals_models_v1.joblib"))
    gates, rates = goals_artifact["skill_gate"], goals_artifact["base_rates"]
    lines = result["goals"]["lines"]
    for market, key in (("over_15", "1.5"), ("over_25", "2.5"), ("over_35", "3.5")):
        assert lines[key]["source"] == ("model" if gates[market] == "model" else "baseline"), market
        if gates[market] == "baseline":  # the base rate is served (a monotonic cap against a lower line can only lower it)
            assert lines[key]["over_pct"] <= round(rates[market] * 100.0, 1) + 0.06
    assert result["goals"]["btts_source"] == ("model" if gates["btts"] == "model" else "baseline")
    if gates["btts"] == "baseline":
        assert result["goals"]["btts_pct"] == pytest.approx(rates["btts"] * 100.0, abs=0.06)
    assert lines["1.5"]["over_pct"] >= lines["2.5"]["over_pct"] >= lines["3.5"]["over_pct"]
    assert lines["0.5"]["over_pct"] >= lines["1.5"]["over_pct"]
    for market, (filename, *_rest) in COUNT_MODELS.items():
        if not ARTIFACT.with_name(filename).exists():  # the league feed never records this statistic: the market is not served
            assert result[market] is None, market
            continue
        artifact = joblib.load(ARTIFACT.with_name(filename))
        assert result[market]["model_skill"] == regression_model_skill(artifact), market
        assert result[market]["expected_home"] + result[market]["expected_away"] == pytest.approx(result[market]["expected_total"], abs=0.2)
    assert result["referee"]["avg_cards"] > 0 and result["referee"]["avg_fouls"] > 0
    assert result["home_team"]["id"] == home_id and result["data_cutoff"]


@league_params
def test_prediction_of_the_served_choice_matches_the_artifact_decision(league):
    _COMP, ARTIFACT = league
    import joblib

    from src.api.league_prediction import compute_league_prediction

    match_id, home_id, away_id = upcoming_match(_COMP.id)
    artifact = joblib.load(ARTIFACT)
    result = compute_league_prediction(home_id, away_id, match_id, _COMP.key)
    assert result["model_skill"] == ("model" if artifact["decision"]["serving"] == "model" else "baseline")
    assert (result["model_note"] is None) == (artifact["decision"]["serving"] == "model")


def test_model_audit_is_empty_for_a_competition_without_a_model():
    from src.api.routes.predict import get_model_audit

    payload = get_model_audit(season="2025_26", competition="champions_league")
    assert payload["model_available"] is False and payload["matches"] == [] and payload["competition_id"] == 2


@league_params
def test_the_report_keeps_the_locked_season_out_of_every_choice(league):
    _COMP, ARTIFACT = league
    import json

    from src.config import REPORTS_DIR

    report = json.loads((REPORTS_DIR / "models" / f"{_COMP.key}_walk_forward.json").read_text(encoding="utf-8"))
    protocol = report["protocol"]
    assert set(protocol["locked_monitoring"]).isdisjoint(protocol["outer_seasons"])
    assert report["folds"]["2026_27"]["locked_monitoring"] and report["decision"]["serving"] in ("model", "elo_baseline")


def finished_match(competition_id: int, first: bool):
    """A finished match of the league's first stored season (``first``) or of its latest season with a finished match."""
    conn = sqlite3.connect(DB_PATH)
    try:
        season = conn.execute(f"SELECT {'MIN' if first else 'MAX'}(season) FROM matches WHERE competition_id = ? AND home_score IS NOT NULL",
                              (competition_id,)).fetchone()[0]
        return conn.execute("SELECT match_id, home_id, away_id, season FROM matches WHERE competition_id = ? AND season = ? AND home_score IS NOT NULL "
                            "ORDER BY match_date DESC LIMIT 1", (competition_id, season)).fetchone()
    finally:
        conn.close()


@league_params
def test_a_finished_match_is_served_from_models_that_never_saw_its_season(league):
    _COMP, ARTIFACT = league
    if not ARTIFACT.with_name("walk_forward_v1.joblib").exists():
        pytest.skip("No walk-forward artifact")
    from src.api.league_prediction import compute_league_prediction
    from src.config import LOCKED_SEASONS

    match_id, home_id, away_id, season = finished_match(_COMP.id, first=False)
    result = compute_league_prediction(home_id, away_id, match_id, _COMP.key)
    basis = result["prediction_basis"]
    assert basis["kind"] == "walk_forward" and basis["season"] == season
    assert basis["trained_seasons"] and all(s < season and s not in LOCKED_SEASONS for s in basis["trained_seasons"])
    outcome = result["outcome"]
    assert outcome["home_win_pct"] + outcome["draw_pct"] + outcome["away_win_pct"] == pytest.approx(100.0, abs=0.5)
    match_id, home_id, away_id, _ = finished_match(_COMP.id, first=True)
    with pytest.raises(LookupError):  # the first stored season has no earlier season to train on: no honest prediction
        compute_league_prediction(home_id, away_id, match_id, _COMP.key)
    upcoming = upcoming_match(_COMP.id)
    assert compute_league_prediction(upcoming[1], upcoming[2], upcoming[0], _COMP.key)["prediction_basis"]["kind"] == "production"


def test_walk_forward_folds_train_only_on_earlier_unlocked_seasons():
    import pandas as pd

    from src.models.train_league_walk_forward import fold_rows, fold_seasons

    assert fold_seasons(["2021_22", "2019_20", "2020_21"]) == ["2020_21", "2021_22"]
    table = pd.DataFrame({"season": ["2019_20", "2020_21", "2026_27", "2026_27"], "home_score": [1, 2, 0, None], "away_score": [0, 2, 1, None]})
    assert fold_rows(table, "2020_21")["season"].tolist() == ["2019_20"]
    assert "2026_27" not in fold_rows(table, "2027_28")["season"].tolist()  # the locked season never trains a fold


@league_params
def test_the_fixture_list_carries_the_prediction_of_the_current_week(league):
    _COMP, _ARTIFACT = league
    from src.api.routes.fixtures import get_grouped_fixtures

    payload = get_grouped_fixtures(competition=_COMP.key)
    matches = [m for gw in payload["gameweeks"] for day in gw["days"] for m in day["matches"]]
    current = [m for m in matches if m["gameweek"] == payload["current_gameweek"] and m["status"] == "UPCOMING"]
    if not current:
        pytest.skip("No unplayed match in the current week")
    assert all(m["prediction"] and m["prediction"]["favorite_label"] for m in current)
    assert all(m["prediction"] is None for m in matches if m["status"] == "COMPLETED")


@league_params
def test_the_model_tracking_page_scores_finished_matches_out_of_sample(league):
    _COMP, ARTIFACT = league
    if not ARTIFACT.with_name("walk_forward_v1.joblib").exists():
        pytest.skip("No walk-forward artifact")
    from src.api.routes.predict import get_model_audit

    _, _, _, season = finished_match(_COMP.id, first=False)
    payload = get_model_audit(season=season, competition=_COMP.key)
    played = [m for m in payload["matches"] if m["is_played"]]
    assert payload["model_available"] and played
    assert {m["evaluation_type"] for m in played} <= {"walk_forward", "prospective"}  # never a model that saw the match
    assert all(s < season for m in played if m["evaluation_type"] == "walk_forward" for s in m["trained_seasons"])
    overall = payload["overall"]
    assert overall["total_audited_matches"] == len(played) == overall["walk_forward_matches_count"] + overall["prospective_matches_count"]
    assert payload["benchmark"]["scores"]["model"]["n"] == len(played) and "base_rate" in payload["benchmark"]["scores"]
    _, _, _, first = finished_match(_COMP.id, first=True)
    assert get_model_audit(season=first, competition=_COMP.key)["overall"]["total_audited_matches"] == 0


def test_the_pending_weeks_follow_the_calendar_not_the_highest_played_round():
    import pandas as pd

    from src.analytics.league_model_audit import upcoming_rows

    now = pd.Timestamp("2026-12-08 12:00")
    rows = [(15, "2026-12-05", 1), (15, "2026-12-06", 1), (16, "2026-12-12", None), (17, "2026-12-19", None), (18, "2027-01-03", None),
            (23, "2026-12-02", 2), (23, "2027-02-07", None),  # two matches of week 23 brought forward to December and played
            (23, "2027-02-08", None), (8, "2026-10-10", 1), (8, "2026-10-11", 1),
            (8, "2026-12-09", None)]  # a week-8 match postponed to tomorrow (the rest of week 8 was played in October)
    frame = pd.DataFrame(rows, columns=["gameweek", "kickoff", "home_score"]).assign(kickoff=lambda f: pd.to_datetime(f["kickoff"]))
    pending = frame[upcoming_rows(frame, now)]
    assert sorted(pending["gameweek"].tolist()) == [8, 16, 17]
