"""The official league feeds (Bundesliga, LaLiga, Lega Serie A) feed the national-league model through the same columns as TheStatsAPI."""

import json
import sqlite3

import numpy as np
import pytest

from src.features.build_league_features import PENALTY_XG, load_league_matches, load_player_lines

COMPETITION = 78
HOME, AWAY = 101, 202


def _side(xg, shots, throws=None):
    return {"expected_goals": xg, "shots": shots, "shots_on_target": 4.0, "possession": 50.0, "passes": 400.0, "passes_completed": 340.0,
            "corners": 5.0, "offsides": 2.0, "throw_ins": throws, "fouls": 11.0, "yellow_cards": 2.0, "red_cards": 0.0, "saves": 3.0}


def _database(xg_per_match):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE matches (match_id INTEGER PRIMARY KEY, competition_id INTEGER, season TEXT, gameweek INTEGER, match_date TEXT,
                    time_label TEXT, home_id INTEGER, away_id INTEGER, home_name TEXT, away_name TEXT, home_score INTEGER, away_score INTEGER,
                    status TEXT, referee_name TEXT)""")
    conn.execute("CREATE TABLE external_match_payloads (match_id INTEGER, provider TEXT, kind TEXT, provider_match_id TEXT, payload TEXT, fetched_at_utc TEXT)")
    for i, xg in enumerate(xg_per_match, start=1):
        conn.execute("INSERT INTO matches VALUES (?, ?, '2024_25', ?, ?, '15:30', ?, ?, 'H', 'A', 2, 1, 'COMPLETED', 'Ref')",
                     (i, COMPETITION, i, f"2024-09-{i:02d}", HOME, AWAY))
        stats = {"home": _side(xg, 14.0), "away": _side(0.9 if xg is not None else None, 9.0)}
        conn.execute("INSERT INTO external_match_payloads VALUES (?, 'BUNDESLIGA', 'team_stats', ?, ?, 'now')", (i, str(i), json.dumps(stats)))
        summary = {"competitors": [{"homeAway": "home", "team_id": 7}, {"homeAway": "away", "team_id": 8}],
                   "events": [{"type": "penalty---scored", "team_id": 7}, {"type": "penalty---saved", "team_id": 7},
                              {"type": "var---penalty-awarded", "team_id": 8}, {"type": "goal", "team_id": 8}]}
        conn.execute("INSERT INTO external_match_payloads VALUES (?, 'ESPN', 'summary', ?, ?, 'now')", (i, str(i), json.dumps(summary)))
        players = {"data": [{"player_id": "1", "team_id": str(HOME), "position": "G", "started": True, "minutes_played": 90, "rating": None},
                            {"player_id": "2", "team_id": str(AWAY), "position": "F", "started": False, "minutes_played": 20, "rating": None}]}
        conn.execute("INSERT INTO external_match_payloads VALUES (?, 'BUNDESLIGA', 'player_stats', ?, ?, 'now')", (i, str(i), json.dumps(players)))
    return conn


def test_feed_team_stats_fill_the_model_columns_and_espn_penalties_give_non_penalty_xg():
    frame = load_league_matches(_database([2.0] * 4), COMPETITION)
    row = frame.iloc[0]
    assert row["home_shots"] == 14.0 and row["away_shots"] == 9.0 and row["home_accurate_passes"] == 340.0
    assert np.isnan(row["home_big_chances"]) and np.isnan(row["home_touches_box"]) and np.isnan(row["home_throws"])
    # two home attempts (scored + saved); an awarded-by-VAR event is not an attempt
    assert row["home_np_xg"] == pytest.approx(2.0 - 2 * PENALTY_XG)
    assert row["away_np_xg"] == pytest.approx(0.9)


def test_an_outcome_statistic_below_the_coverage_threshold_is_dropped_for_the_whole_league():
    frame = load_league_matches(_database([2.0, 2.0, 2.0, None]), COMPETITION)  # xG in 75% of played matches
    assert frame["home_xg"].isna().all() and frame["home_np_xg"].isna().all()
    assert frame["home_shots"].notna().all()  # a fully recorded statistic stays


def test_feed_player_lines_use_local_team_ids_for_the_side_and_carry_no_rating():
    lines = load_player_lines(_database([2.0] * 2), COMPETITION)
    assert len(lines) == 4
    assert set(lines.loc[lines["player_id"] == "1", "side"]) == {"home"} and set(lines.loc[lines["player_id"] == "2", "side"]) == {"away"}
    assert lines["rating"].isna().all() and lines.loc[lines["player_id"] == "1", "started"].all()
