"""Offline tests for Premier League match-detail event parsing (assists, penalty goals, cards)."""

from src.analytics.player_ratings import calculate_detailed_match_score
from src.api.routes.matches import _build_player_match_stats_dict, _parse_detail_events

SCORER, ASSISTER, PEN_TAKER, OWN_GOALER, SENT_OFF = 1, 2, 3, 4, 5

EVENTS = [
    {"type": "G", "description": "G", "personId": SCORER, "assistId": ASSISTER, "clock": {"label": "17'00"}},
    {"type": "G", "description": "G", "personId": ASSISTER, "assistId": SCORER, "clock": {"label": "87'00"}},
    {"type": "G", "description": "G", "personId": SCORER, "clock": {"label": "82'00"}},
    {"type": "P", "description": "P", "personId": PEN_TAKER, "clock": {"label": "55'00"}},
    {"type": "O", "description": "O", "personId": OWN_GOALER, "clock": {"label": "60'00"}},
    {"type": "B", "description": "Y", "personId": SENT_OFF, "clock": {"label": "30'00"}},
    {"type": "B", "description": "YR", "personId": SENT_OFF, "clock": {"label": "70'00"}},
]

EMPTY_STREAM = {k: {} for k in (
    "fouls_lost", "fouls_won", "key_passes", "shots", "shots_ot", "offsides", "pens_won", "pens_conceded", "pens_missed", "saves",
)}


def test_assists_are_read_from_the_goal_event_assist_id():
    counts = _parse_detail_events(EVENTS)
    assert counts["assists"] == {ASSISTER: 1, SCORER: 1}


def test_penalty_goals_count_and_own_goals_do_not():
    counts = _parse_detail_events(EVENTS)
    assert counts["goals"] == {SCORER: 2, ASSISTER: 1, PEN_TAKER: 1}
    assert OWN_GOALER not in counts["goals"]


def test_second_yellow_dismissal_counts_as_a_red_card():
    counts = _parse_detail_events(EVENTS)
    assert counts["yc"] == {SENT_OFF: 1}
    assert counts["rc"] == {SENT_OFF: 1}


def test_goal_plus_assist_midfielder_gets_the_assist_credit_in_the_match_rating():
    events = [
        {"type": "G", "description": "G", "personId": SCORER, "assistId": 9, "clock": {"label": "17'00"}},
        {"type": "G", "description": "G", "personId": 9, "assistId": SCORER, "clock": {"label": "87'00"}},
    ]
    stats = _build_player_match_stats_dict(SCORER, 90, _parse_detail_events(events), EMPTY_STREAM)
    assert (stats["goals"], stats["assists"]) == (1, 1)
    rating = calculate_detailed_match_score(stats, "M", team_score=2, opp_score=0)
    # 6.0 base + 1.40 goal + 0.80 assist + 0.35 clean sheet + 0.25 win
    assert rating["overall"] == 8.8


def test_stream_key_passes_count_set_up_shots_but_not_goals(tmp_path):
    import json

    from src.api.routes.matches import _parse_stream_events

    stream = tmp_path / "1_stream.json"
    stream.write_text(json.dumps({"events": {"content": [
        {"type": "attempt saved", "text": "Attempt saved. A shot. Assisted by B.", "playerIds": [10, 20]},
        {"type": "miss", "text": "Attempt missed. A shot. Assisted by B with a through ball.", "playerIds": [11, 20]},
        {"type": "post", "text": "A hits the post. Assisted by C.", "playerIds": [10, 30]},
        {"type": "goal", "text": "Goal! A scores. Assisted by B.", "playerIds": [10, 20]},
        {"type": "attempt blocked", "text": "Attempt blocked. Solo effort.", "playerIds": [10]},
    ]}}))
    _, counts = _parse_stream_events(stream, [])
    assert counts["key_passes"] == {20: 2, 30: 1}
    # The post is a chance created but stays out of the shot tally, as before.
    assert counts["shots"] == {10: 3, 11: 1}


def test_key_passes_raise_the_match_rating():
    base = {"minutes": 90, "goals": 0, "assists": 0}
    plain = calculate_detailed_match_score(base, "M", team_score=1, opp_score=1)
    creator = calculate_detailed_match_score({**base, "key_passes": 4}, "M", team_score=1, opp_score=1)
    assert round(creator["overall"] - plain["overall"], 2) == 0.6


def test_external_key_passes_exclude_the_assists_they_already_contain():
    from src.analytics.player_ratings import score_external_player_entry

    entry = {"minutes_played": 90, "position": "M", "passing": {"assists": 1, "key_passes": 3}}
    with_kp = score_external_player_entry(entry, 1, 0)
    no_kp = score_external_player_entry({**entry, "passing": {"assists": 1, "key_passes": 1}}, 1, 0)
    # 3 key passes including 1 assist -> 2 non-assist chances -> +0.30
    assert round(with_kp["overall"] - no_kp["overall"], 2) == 0.3


def test_player_index_credits_penalty_goals(tmp_path):
    import json

    from src.processing.build_player_index import _extract_details_for_matches

    details = {
        "id": 77,
        "teams": [{"team": {"id": 1, "name": "Home"}, "score": 2}, {"team": {"id": 2, "name": "Away"}, "score": 0}],
        "teamLists": [
            {"teamId": 1, "lineup": [{"id": SCORER}, {"id": PEN_TAKER}], "substitutes": []},
            {"teamId": 2, "lineup": [{"id": OWN_GOALER}], "substitutes": []},
        ],
        "events": [
            {"type": "G", "personId": SCORER, "assistId": PEN_TAKER, "clock": {"label": "10'00"}},
            {"type": "P", "personId": PEN_TAKER, "clock": {"label": "50'00"}},
        ],
    }
    path = tmp_path / "77_details.json"
    path.write_text(json.dumps(details))
    players, logs = _extract_details_for_matches([path], {}, "2026_27")
    assert players[PEN_TAKER]["total_goals"] == 1
    assert players[PEN_TAKER]["total_assists"] == 1
    assert logs[PEN_TAKER][0]["goals"] == 1


def test_own_goal_is_credited_to_the_team_the_scorer_does_not_play_for(monkeypatch):
    # PulseLive files an own goal ("O") under the team it counts for; it must not be flipped again.
    from src.api import state
    from src.api.routes.matches import _build_key_timeline

    monkeypatch.setattr(state, "resolve_player_photo", lambda pid: None, raising=False)
    details = {
        "teams": [{"team": {"id": 21, "name": "Spurs"}}, {"team": {"id": 12, "name": "Man Utd"}}],
        "teamLists": [
            {"teamId": 21, "lineup": [{"id": 1, "name": {"display": "Spurs Forward"}}], "substitutes": []},
            {"teamId": 12, "lineup": [{"id": 2, "name": {"display": "United Defender"}}], "substitutes": []},
        ],
    }
    events = [{"type": "O", "personId": 2, "teamId": 21, "clock": {"label": "83'00"}, "score": {"homeScore": 1, "awayScore": 0}}]
    goals = [item for item in _build_key_timeline(details, events, []) if item["type"] == "goal"]
    assert len(goals) == 1
    assert goals[0]["is_own_goal"] and goals[0]["team_id"] == 21 and goals[0]["team_name"] == "Spurs"
