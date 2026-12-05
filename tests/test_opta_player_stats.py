"""Offline tests for Opta per-player match stats: fetch, sync scheduling, match page and rating (no network)."""

import os
from datetime import datetime, timedelta, timezone

from src.analytics.player_ratings import (
    OPTA_POSITION_MEAN_PER90,
    calculate_detailed_match_score,
    opta_rating_component,
)
from src.api.routes.matches import _build_player_match_stats_dict
from src.ingest.fetch_season_data import fetch_match_player_stats, match_participant_ids
from src.ingest.sync_season_data import PLAYER_STATS_SETTLE_HOURS, PLAYER_STATS_SINCE, player_stats_due

DETAILS = {
    "teamLists": [
        {"teamId": 1, "lineup": [{"id": 10}, {"id": 11}], "substitutes": [{"id": 12}, {"id": 13}]},
        {"teamId": 2, "lineup": [{"id": 20}], "substitutes": []},
    ],
    "events": [{"type": "S", "description": "ON", "personId": 12}, {"type": "S", "description": "OFF", "personId": 11}],
}


class _Resp:
    def __init__(self, status, payload):
        self.status_code = status
        self._payload = payload

    def json(self):
        return self._payload


class _Session:
    def __init__(self, fail_ids=()):
        self.fail_ids = set(fail_ids)
        self.calls = []

    def get(self, url, params=None, timeout=None):
        pid = int(url.rstrip("/").split("/")[-1])
        self.calls.append((pid, params))
        if pid in self.fail_ids:
            return _Resp(500, {})
        return _Resp(200, {"stats": [{"name": "touches", "value": 40.0}, {"name": "won_tackle", "value": 2.0}]})


def test_participants_are_starters_and_substitutes_who_came_on():
    assert match_participant_ids(DETAILS) == [10, 11, 12, 20]


def test_match_player_stats_are_fetched_per_participant_with_the_fixture_filter():
    session = _Session()
    payload = fetch_match_player_stats(session, 99, DETAILS, workers=2, delay=0)
    assert set(payload["players"]) == {"10", "11", "12", "20"}
    assert payload["players"]["10"] == {"touches": 40, "won_tackle": 2}
    assert all(params == {"fixtures": 99} for _, params in session.calls)


def test_one_failed_player_drops_the_whole_match_so_it_is_retried():
    assert fetch_match_player_stats(_Session(fail_ids={11}), 99, DETAILS, workers=2, delay=0) is None


def _fixture(kickoff):
    return {"status": "C", "kickoff": {"millis": kickoff.timestamp() * 1000}}


def test_player_stats_are_due_only_for_finished_matches_from_the_cutoff(tmp_path):
    kickoff = PLAYER_STATS_SINCE + timedelta(days=1)
    assert player_stats_due(_fixture(kickoff), None)
    assert not player_stats_due(_fixture(PLAYER_STATS_SINCE - timedelta(hours=1)), None)
    assert not player_stats_due({**_fixture(kickoff), "status": "L"}, None)


def test_an_early_fetch_is_refetched_once_after_the_settle_window(tmp_path):
    kickoff = PLAYER_STATS_SINCE + timedelta(days=1)
    cached = tmp_path / "1_playerstats.json.gz"
    cached.write_text("{}")
    early = (kickoff + timedelta(hours=2)).timestamp()
    os.utime(cached, (early, early))
    settled = kickoff + timedelta(hours=PLAYER_STATS_SETTLE_HOURS + 1)
    assert not player_stats_due(_fixture(kickoff), cached, now=kickoff + timedelta(hours=3))
    assert player_stats_due(_fixture(kickoff), cached, now=settled)
    late = settled.timestamp()
    os.utime(cached, (late, late))
    assert not player_stats_due(_fixture(kickoff), cached, now=settled + timedelta(hours=1))
    assert player_stats_due(_fixture(kickoff), cached, force=True, now=datetime.now(timezone.utc))


EMPTY = {k: {} for k in ("goals", "assists", "yc", "rc", "sub_on", "sub_off")}
EMPTY_STREAM = {k: {} for k in (
    "fouls_lost", "fouls_won", "key_passes", "shots", "shots_ot", "offsides", "pens_won", "pens_conceded", "pens_missed", "saves",
)}


def test_opta_stats_replace_event_counts_and_key_passes_exclude_the_assist():
    ev = {**EMPTY, "assists": {7: 1}}
    opta = {"mins_played": 93, "total_att_assist": 5, "total_scoring_att": 2, "ontarget_scoring_att": 1,
            "fouls": 3, "goals_conceded": 1, "total_pass": 40, "accurate_pass": 35, "won_tackle": 2}
    stats = _build_player_match_stats_dict(7, 90, ev, EMPTY_STREAM, opta)
    assert stats["minutes"] == 93
    assert stats["key_passes"] == 4
    assert (stats["shots"], stats["shots_ontarget"], stats["fouls_committed"]) == (2, 1, 3)
    assert stats["goals_conceded"] == 1
    assert (stats["passes"], stats["accurate_passes"], stats["tackles"]) == (40, 35, 2)
    assert stats["detail_stats"]["total_pass"] == 40
    assert stats["detail_stats"]["interception"] == 0  # omitted by the feed, shown as zero


def test_without_opta_the_event_counts_stay_and_no_detail_block_is_sent():
    stats = _build_player_match_stats_dict(7, 90, EMPTY, EMPTY_STREAM)
    assert stats["detail_stats"] is None
    assert "goals_conceded" not in stats


def test_opta_component_is_centred_on_the_position_average():
    # A midfielder whose weighted actions equal the position mean per 90 adds nothing.
    mean = OPTA_POSITION_MEAN_PER90["M"]
    average = {"mins_played": 90, "ball_recovery": mean / 0.04}
    assert abs(opta_rating_component(average, "M")) < 1e-9
    busy = {"mins_played": 90, "won_tackle": 4, "interception": 4, "ball_recovery": 8}
    # 4 x 0.12 + 4 x 0.10 + 8 x 0.04 = 1.20, minus the midfielder mean 0.659
    assert round(opta_rating_component(busy, "M"), 3) == 0.541


def test_clean_sheet_uses_goals_conceded_while_on_the_pitch():
    stats = {"minutes": 90, "goals": 0, "assists": 0}
    # The team lost 0-1 but the goal came after this defender went off.
    opta = {"mins_played": 70, "goals_conceded": 0, "ball_recovery": OPTA_POSITION_MEAN_PER90["D"] / 0.04 * 70 / 90}
    with_opta = calculate_detailed_match_score({**stats, "minutes": 70}, "D", team_score=0, opp_score=1, opta=opta)
    without = calculate_detailed_match_score({**stats, "minutes": 70}, "D", team_score=0, opp_score=1)
    assert round(with_opta["overall"] - without["overall"], 2) == 0.7  # +0.85 clean sheet instead of +0.15


def test_finished_match_signature_changes_when_player_stats_arrive(tmp_path, monkeypatch):
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "build_static_site", Path(__file__).resolve().parents[1] / "scripts" / "ops" / "build_static_site.py"
    )
    site = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(site)
    monkeypatch.setattr("src.config.MATCHES_RAW_DIR", tmp_path)
    before = site.finished_match_signature(5)
    (tmp_path / "5_playerstats.json.gz").write_text("{}")
    after = site.finished_match_signature(5)
    assert before != after
    assert before.startswith(f"v{site.MATCH_PAGE_VERSION}|")


MATCH = {
    "teams": [{"score": 2}, {"score": 0}],
    "teamLists": [
        {"lineup": [{"id": 1, "matchPosition": "M"}, {"id": 2, "matchPosition": "D"}],
         "substitutes": [{"id": 3, "matchPosition": "F"}, {"id": 4, "matchPosition": "F"}]},
        {"lineup": [{"id": 9, "matchPosition": "G"}], "substitutes": []},
    ],
    "events": [
        {"type": "G", "personId": 1, "assistId": 2, "clock": {"label": "17'00"}},
        {"type": "P", "personId": 1, "clock": {"label": "70'00"}},
        {"type": "S", "description": "OFF", "personId": 2, "clock": {"label": "60'00"}},
        {"type": "S", "description": "ON", "personId": 3, "clock": {"label": "60'00"}},
    ],
}


def test_match_performances_count_penalties_assists_and_skip_unused_subs():
    from src.analytics.match_player_stats import compute_match_player_performances

    perf = compute_match_player_performances(MATCH, [], {1: {"mins_played": 90, "total_att_assist": 3, "goals_conceded": 0}})
    assert set(perf) == {1, 2, 3, 9}  # 4 never came on
    assert perf[1]["stats"]["goals"] == 2 and perf[1]["stats"]["key_passes"] == 3
    assert perf[2]["stats"]["assists"] == 1 and perf[2]["stats"]["minutes"] == 60
    assert perf[3]["stats"]["minutes"] == 30 and not perf[3]["is_starter"]
    assert perf[9]["side"] == "away"
    assert perf[1]["rating"] > perf[9]["rating"]


def test_log_match_rating_prefers_the_stored_match_page_rating():
    from src.analytics.player_ratings import log_match_rating

    assert log_match_rating({"match_rating": 8.4, "minutes": 90}, "M", {}, 1) == 8.4
    assert log_match_rating({"match_rating": None, "minutes": 5}, "M", {}, 1) is None
    legacy = log_match_rating({"match_id": 1, "minutes": 90, "goals": 1}, "M", {}, 1)
    assert legacy is not None  # logs without the key fall back to the single-match score


def test_opta_compare_metrics_are_per_90_and_hidden_under_45_minutes():
    from src.api.routes.players import _add_opta_log, _opta_compare_metrics

    bucket: dict = {}
    _add_opta_log(bucket, {"mins_played": 30, "won_tackle": 2, "total_tackle": 4}, 30)
    short = _opta_compare_metrics(bucket)
    assert short["opta_matches"] == 1 and short["opta_tackles_won_per_90"] is None
    _add_opta_log(bucket, {"mins_played": 60, "won_tackle": 1, "total_tackle": 2, "accurate_pass": 30, "total_pass": 40}, 60)
    full = _opta_compare_metrics(bucket)
    assert full["opta_tackles_won_per_90"] == 3.0  # 3 tackles in 90 minutes
    assert full["opta_tackle_success_pct"] == 50.0
    assert full["opta_pass_accuracy"] == 75.0
    assert full["opta_aerial_win_pct"] is None  # no aerial duels: no rate
    assert _opta_compare_metrics({})["opta_matches"] == 0
