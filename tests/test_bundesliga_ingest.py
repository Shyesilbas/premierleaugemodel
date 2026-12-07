"""Offline tests of the Bundesliga provider, the DFL/ESPN pairing and totals, and the match page builder."""

from src.api.bundesliga_match_details import build_bundesliga_match_details
from src.ingest.providers.bundesliga import (
    BundesligaProvider,
    dfl_season_id,
    local_match_id,
    local_team_id,
)
from src.ingest.sync_bundesliga_match_data import american_to_decimal, match_totals, odds_row, pair_events


def _fixture(match_id="DFL-MAT-J043J2", home="FC Bayern München", away="SC Paderborn 07", score=(3, 1), ko="2026-12-05T14:30:00+0000"):
    return {
        "matchId": match_id, "_season": "2026_27", "matchday": 12, "matchStatus": "FINAL_WHISTLE", "matchDateFixed": True,
        "plannedKickOff": ko, "kickOff": "2026-12-05T14:32:10+0000",
        "score": {"home": {"fulltime": score[0]}, "away": {"fulltime": score[1]}},
        "teams": {"home": {"dflDatalibraryClubId": "DFL-CLU-00000G", "nameFull": home, "threeLetterCode": "FCB"},
                  "away": {"dflDatalibraryClubId": "DFL-CLU-000N6L", "nameFull": away, "threeLetterCode": "SCP"}},
    }


def test_ids_and_season_ids():
    assert local_match_id("DFL-MAT-J043J2") == 3_000_000_000 + int("J043J2", 36)
    assert local_team_id("DFL-CLU-00000G") == 30_000_016
    assert dfl_season_id("2019_20") == "DFL-SEA-0001K3"
    assert dfl_season_id("2026_27") == "DFL-SEA-0001KA"


def test_fixture_row_uses_planned_kickoff_and_scores():
    row = BundesligaProvider(78, "bundesliga").normalize_fixture_record(_fixture())
    assert row["status"] == "COMPLETED" and (row["home_score"], row["away_score"]) == (3.0, 1.0)
    assert row["time_label"] == "14:30 GMT" and row["match_date"] == "2026-12-05"
    assert row["home_id"] == 30_000_016 and row["ground_name"] == ""


def test_pairing_by_time_and_score_then_names():
    a = _fixture("DFL-MAT-000001", "FC Bayern München", "SC Paderborn 07", (1, 1))
    b = _fixture("DFL-MAT-000002", "1. FC Köln", "FC Augsburg", (1, 1))
    events = [
        {"id": "9", "date": "2026-12-05T14:30Z", "home": "FC Cologne", "away": "FC Augsburg", "home_score": "1", "away_score": "1"},
        {"id": "8", "date": "2026-12-05T14:30Z", "home": "Bayern Munich", "away": "SC Paderborn 07", "home_score": "1", "away_score": "1"},
        {"id": "7", "date": "2026-12-05T14:30Z", "home": "Other", "away": "Club", "home_score": "0", "away_score": "2"},
    ]
    assert pair_events([a, b], events) == {local_match_id("DFL-MAT-000001"): "8", local_match_id("DFL-MAT-000002"): "9"}


def test_pairing_falls_back_to_names_when_the_result_was_awarded():
    played = _fixture("DFL-MAT-000003", "1. FC Union Berlin", "VfL Bochum 1848", (1, 1))
    other = _fixture("DFL-MAT-000004", "1. FSV Mainz 05", "FC Bayern München", (2, 1))
    events = [
        {"id": "1", "date": "2026-12-05T14:30Z", "home": "1. FC Union Berlin", "away": "VfL Bochum", "home_score": "0", "away_score": "2"},
        {"id": "2", "date": "2026-12-05T14:30Z", "home": "Hamburg SV", "away": "Werder Bremen", "home_score": "0", "away_score": "3"},
    ]
    pairs = pair_events([played, other], events)
    assert pairs == {local_match_id("DFL-MAT-000003"): "1"}  # weak names and a different score are not paired


def test_totals_prefer_dfl_corners_and_skip_zero_xg():
    dfl = {"cornerKicks": {"homeValue": 7, "awayValue": 4}, "xGoals": {"homeValue": 0, "awayValue": 0}}
    espn = {"teams": [
        {"homeAway": "home", "statistics": {"wonCorners": "6", "totalShots": "15", "shotsOnTarget": "3", "saves": "1", "foulsCommitted": "7", "yellowCards": "3", "redCards": "0"}},
        {"homeAway": "away", "statistics": {"wonCorners": "4", "totalShots": "15", "shotsOnTarget": "2", "saves": "3", "foulsCommitted": "10", "yellowCards": "1", "redCards": "1"}},
    ], "venue": "Veltins Arena"}
    totals = match_totals(dfl, espn)
    assert totals["total_corners"] == 11 and totals["total_shots"] == 30 and totals["total_cards"] == 5
    assert "home_xg" not in totals and totals["ground_name"] == "Veltins Arena"


def test_odds_conversion():
    assert american_to_decimal("+370") == 4.7
    assert american_to_decimal("-160") == 1.625
    espn = {"odds": {"provider": "DraftKings", "moneyline": {
        "home": {"open": {"odds": "+310"}, "close": {"odds": "+370"}},
        "draw": {"open": {"odds": "+275"}, "close": {"odds": "+290"}},
        "away": {"open": {"odds": "-145"}, "close": {"odds": "-160"}}},
        "total": {"over": {"open": {"line": "o2.5", "odds": "-175"}, "close": {"line": "o2.5", "odds": "-155"}},
                  "under": {"open": {"line": "u2.5", "odds": "+125"}, "close": {"line": "u2.5", "odds": "+125"}}}}}
    row = odds_row(espn)
    assert row["bookmaker"] == "DraftKings" and row["draw_last_seen"] == 3.9 and row["over_25_last_seen"] == 1.6452


def test_match_page_credits_own_goal_to_reach_final_score():
    match = {"match_id": 1, "kickoff_label": "", "ground_name": "", "referee_name": None, "status": "COMPLETED",
             "home_id": 10, "home_name": "Home", "home_score": 0, "away_id": 20, "away_name": "Away", "away_score": 1}
    summary = {
        "competitors": [{"homeAway": "home", "team_id": "h"}, {"homeAway": "away", "team_id": "a"}],
        "rosters": [], "teams": [],
        "events": [{"type": "own-goal", "clock": "30'", "team_id": "h", "participants": [{"id": "5", "name": "Defender"}]}],
    }
    page = build_bundesliga_match_details(match, {}, {"summary": summary}, [])
    goal = page["timeline"][0]
    assert goal["is_own_goal"] and goal["team_id"] == 20 and goal["score"] == "0 - 1"
