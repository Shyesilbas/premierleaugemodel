"""Offline tests of the Ligue 1 provider, LFP Opta statistics mapping, derived payloads and the match page builder."""

from src.api.ligue1_match_details import XG_LABEL, build_ligue1_match_details
from src.competitions import get_competition
from src.ingest.derived_payloads import (
    ligue1_team_stats_payload,
    lfp_expected_goals,
    lfp_opta_sides,
    lfp_people,
    player_stats_from_espn_and_lfp,
)
from src.ingest.providers.lfp import (
    LFPProvider,
    _unique,
    has_kickoff_time,
    local_match_id,
    local_team_id,
    team_name,
    trim_gameweek,
    trim_match,
)
from src.ingest.sync_ligue1_match_data import referee_name, stadium_name

MATCH = "l1_championship_match_70123"


def _side(short_id=None, club_id="l1_championship_club_2026_30", name="Paris Saint-Germain", trigram="PSG", score=2):
    identity = {"name": name, "trigram": trigram, "assets": {"logo": {"medium": "https://x/psg.png"}}}
    if short_id is not None:
        identity["shortId"] = short_id
    return {"clubId": club_id, "clubIdentity": identity, "score": score}


def _raw_match(match_id=MATCH, period="fullTime", date="2026-12-06T19:45:00.000Z", scores=(2, 1)):
    return {
        "matchId": match_id, "period": period, "date": date, "gameWeekNumber": 15,
        "home": _side(short_id=30, score=scores[0] if scores else None),
        "away": _side(short_id=None, club_id="l1_championship_club_2026_44", name="Stade DE Reims", trigram="REI",
                      score=scores[1] if scores else None),
        "unknownMatch": True,
    }


def _player(shirt, position, stats, country="France"):
    return {"shirtNumber": shirt, "position": position, "playerIdentity": {"countryName": country}, "stats": stats,
            "assets": {"photo": "x"}}


def _page(season="2026_27", home_xg=1.694, away_xg=0.735):
    home_players = {
        "p1": _player(1, 1, {"formation_place": 1, "total_pass": 30, "accurate_pass": 25, "mins_played": 90}),
        "p9": _player(9, 4, {"formation_place": 9, "total_pass": 20, "accurate_pass": 15, "fouls": 2, "yellow_card": 1,
                              "expected_goals": 0.8, "total_att_assist": 2, "total_tackle": 1, "touches": 40,
                              "total_distance": 10450}),
        "p17": _player(17, 3, {"formation_place": 0}, country="Spain"),  # unused substitute
    }
    away_players = {"p21": _player(1, 1, {"formation_place": 1, "total_pass": 25, "accurate_pass": 20, "red_card": 1})}
    return {
        "id": MATCH, "season": season, "votes": {"big": True},
        "officials": [{"type": 2, "name": "ASSISTANT ONE"}, {"type": 1, "name": "Willy DELAJOD"}],
        "stadium": {"name": "STADE LOUIS-II"},
        "home": {"formation": "433", "manager": {"firstName": "Luis", "lastName": "Enrique"}, "players": home_players,
                 "stats": {"possessionPercentage": 61, "corners": 7, "expectedGoals": home_xg}, "assets": {"logo": "x"}},
        "away": {"formation": "3-5-2", "manager": None, "players": away_players,
                 "stats": {"possessionPercentage": 39, "corners": 2, "expectedGoals": away_xg}},
    }


def _espn():
    return {
        "rosters": [
            {"homeAway": "home", "players": [
                {"id": "11", "name": "Keeper", "jersey": "1", "starter": True, "position": "G", "stats": {}},
                {"id": "12", "name": "Striker", "jersey": "9", "starter": True, "position": "F", "stats": {"totalGoals": "2"}},
            ]},
            {"homeAway": "away", "players": [{"id": "21", "name": "Away Keeper", "jersey": "1", "starter": True, "position": "G", "stats": {}}]},
        ],
        "events": [],
        "competitors": [{"team_id": "100", "homeAway": "home"}, {"team_id": "200", "homeAway": "away"}],
        "teams": [{"homeAway": "home", "statistics": {"wonCorners": "7", "totalShots": "15"}},
                  {"homeAway": "away", "statistics": {"wonCorners": "2", "totalShots": "6"}}],
        "referee": "Willy Delajod",
    }


def test_ids_are_stable_and_in_their_own_range():
    assert local_match_id(MATCH) == 8_000_070_123
    assert 80_000_000 <= local_team_id(30) < 90_000_000


def test_matchday_reads_the_club_number_from_club_id_and_ignores_unknown_match():
    week = trim_gameweek([_raw_match(), {"matchId": None}], "2026_27", 15)
    assert len(week) == 1  # ``unknownMatch`` is set on every pre-2023/24 match, only a missing id drops one
    assert week[0]["home_team"]["id"] == 30 and week[0]["away_team"]["id"] == 44  # no shortId: end of clubId


def test_a_replayed_match_listed_twice_is_kept_once():
    first, again = trim_gameweek([_raw_match(), _raw_match()], "2021_22", 3)
    again["date"] = "2021-10-27T19:00:00.000Z"
    assert _unique([first, again]) == [again]


def test_fixture_row_names_and_unscheduled_kickoff():
    provider = LFPProvider(61, "ligue_1")
    row = provider.normalize_fixture_record(trim_gameweek([_raw_match()], "2026_27", 15)[0])
    assert row["status"] == "COMPLETED" and (row["home_score"], row["away_score"]) == (2.0, 1.0)
    assert row["home_id"] == local_team_id(30) and row["away_name"] == "Stade de Reims" and row["gameweek"] == 15
    assert row["time_label"] == "19:45 GMT" and row["ground_name"] == "" and row["referee_name"] is None
    upcoming = trim_gameweek([_raw_match(period="preMatch", date="2026-12-12T23:00:00.000Z", scores=None)], "2026_27", 16)[0]
    assert not has_kickoff_time(upcoming)  # midnight in Paris: the kick-off is not fixed yet
    row = provider.normalize_fixture_record(upcoming)
    assert row["time_label"] == "" and row["status"] == "UPCOMING" and row["home_score"] is None
    assert team_name("Estac Troyes") == "ESTAC Troyes"


def test_match_document_drops_votes_and_logos():
    page = trim_match(_page())
    assert "votes" not in page and "assets" not in page["home"] and "assets" not in page["home"]["players"]["p1"]


def test_player_counts_sum_to_team_totals_under_opta_keys():
    sides = lfp_opta_sides(_page())
    assert sides["home"]["total_pass"] == 50 and sides["home"]["fk_foul_lost"] == 2 and sides["home"]["total_yel_card"] == 1
    assert sides["away"]["total_red_card"] == 1 and sides["home"]["won_corners"] == 7 and sides["home"]["possession_percentage"] == 61
    assert "formation_place" not in sides["home"] and "expected_goals" not in sides["home"]
    assert lfp_opta_sides({"home": {}, "away": {}}) is None


def test_xg_only_from_2024_25():
    assert lfp_expected_goals(_page()) == {"home": 1.69, "away": 0.73}
    assert lfp_expected_goals(_page("2023_24")) is None
    assert lfp_expected_goals(_page(home_xg=0, away_xg=0)) is None
    assert ligue1_team_stats_payload(_page(), _espn())["home"]["expected_goals"] == 1.69


def test_people_and_player_stats_carry_role_coach_and_opta_counts():
    people = lfp_people(_page())
    assert people["home"]["roles"] == {"1": "G", "9": "F", "17": "M"} and people["home"]["countries"]["17"] == "Spain"
    assert people["home"]["coaches"][0]["name"] == "Luis Enrique" and people["home"]["formation"] == "4-3-3"
    assert people["away"]["coaches"] == []
    payload = player_stats_from_espn_and_lfp({"home_id": 100, "away_id": 200}, _espn(), _page())
    striker = next(p for p in payload["data"] if p["player_id"] == "12")
    assert striker["shooting"]["expected_goals"] == 0.8 and striker["passing"]["total_passes"] == 20
    assert striker["passing"]["key_passes"] == 2 and striker["general"]["touches"] == 40
    assert striker["physical"]["distance_km"] == 10.45


def test_referee_and_stadium_spelling():
    assert referee_name(_page()) == "Willy Delajod"
    assert referee_name({"officials": []}) is None
    assert stadium_name(_page()) == "Stade Louis-II"
    assert stadium_name({"stadium": {"name": "Groupama Stadium"}}) == "Groupama Stadium"


def test_match_page_shows_lfp_xg():
    match = {"match_id": local_match_id(MATCH), "home_id": 100, "away_id": 200, "home_name": "Paris Saint-Germain",
             "away_name": "Stade de Reims", "home_score": 2, "away_score": 1, "kickoff_label": "", "ground_name": "Parc des Princes",
             "referee_name": ""}
    result = build_ligue1_match_details(match, {"match": _page()}, {"summary": _espn()}, [])
    labels = [item["label"] for cat in result["team_stats"] for item in cat["items"]]
    assert labels[0] == XG_LABEL
    assert result["metadata"]["home_xg"] == 1.69 and result["metadata"]["referee"] == "Willy Delajod"


def test_zones_count_relegation_from_the_bottom():
    zones = {z["key"]: (z["from"], z["to"]) for z in get_competition("ligue_1").zones}
    assert zones["relegation"] == (-2, -1) and zones["relegation_playoff"] == (-3, -3)


def test_a_postponed_match_takes_the_date_espn_confirmed():
    from datetime import datetime, timezone

    from src.ingest.providers.lfp import with_moved_kickoff
    from src.ingest.sync_ligue1_match_data import _quarter_hour

    listed = trim_gameweek([_raw_match(date="2023-10-29T19:45:00.000Z")], "2023_24", 10)[0]
    moved = with_moved_kickoff(listed, {MATCH: "2023-12-06T20:00:00Z"})
    assert moved["date"] == "2023-12-06T20:00:00Z" and listed["date"] == "2023-10-29T19:45:00.000Z"
    assert _quarter_hour(datetime(2023, 12, 6, 20, 1, 11, tzinfo=timezone.utc)).minute == 0
