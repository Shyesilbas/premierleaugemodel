"""Offline tests of the La Liga provider, gameweek caching, derived payloads, totals and the match page builder."""

from datetime import datetime, timedelta, timezone

from src.api.laliga_match_details import build_laliga_match_details
from src.ingest.derived_payloads import laliga_people, player_stats_from_espn, team_stats_payload
from src.ingest.providers.laliga import (
    LaLigaProvider,
    _needs_refresh,
    has_match_pages,
    local_match_id,
    local_team_id,
    season_path_label,
)
from src.ingest.sync_laliga_match_data import match_totals

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


def _fixture(status="FullTime", time="2026-12-06T16:15:00+01:00", scores=(1, 1)):
    fixture = {
        "id": 501, "slug": "athletic-club-real-madrid", "time": time, "status": status, "week": 15, "_season": "2026_27",
        "home_team": {"id": 1, "nickname": "Athletic Club", "shortname": "ATH", "crest": "https://x/ath.png"},
        "away_team": {"id": 2, "nickname": "Real Madrid", "shortname": "RMA", "crest": "https://x/rma.png"},
        "venue": "Estadio San Mamés",
        "persons_role": [{"name": "VAR Person", "role": 9}, {"name": "Víctor García Verdura", "role": 5}],
    }
    if scores is not None:
        fixture.update(home_score=scores[0], away_score=scores[1])
    return fixture


def _espn():
    return {
        "rosters": [
            {"homeAway": "home", "players": [
                {"id": "11", "name": "Keeper", "jersey": "1", "starter": True, "position": "G", "stats": {"saves": "3"}},
                {"id": "12", "name": "Striker", "jersey": "9", "starter": True, "position": "F",
                 "stats": {"totalGoals": "1", "totalShots": "4", "shotsOnTarget": "2"}},
                {"id": "13", "name": "Sub", "jersey": "17", "starter": False, "subbedIn": True, "position": "SUB", "stats": {}},
            ]},
            {"homeAway": "away", "players": [
                {"id": "21", "name": "Away Keeper", "jersey": "13", "starter": True, "position": "G", "stats": {}},
            ]},
        ],
        "events": [{"type": "substitution", "clock": "70'", "participants": [{"id": "13"}, {"id": "12"}], "team_id": "100"}],
        "competitors": [{"team_id": "100", "homeAway": "home"}, {"team_id": "200", "homeAway": "away"}],
        "teams": [{"homeAway": "home", "statistics": {"wonCorners": "6", "totalShots": "10", "possessionPct": "55"}},
                  {"homeAway": "away", "statistics": {"wonCorners": "2", "totalShots": "7", "possessionPct": "45"}}],
    }


def _page():
    return {
        "id": 501, "home_formation": "4231", "away_formation": "433",
        "stats": {"home": {"won_corners": 6, "total_throws": 22, "total_scoring_att": 10, "possession_percentage": 55.2,
                           "total_pass": 400, "accurate_pass": 340, "total_yel_card": 2},
                  "away": {"won_corners": 2, "total_throws": 18, "total_scoring_att": 7, "possession_percentage": 44.8,
                           "total_pass": 300, "accurate_pass": 240, "total_red_card": 1}},
        "lineups": {
            "home": {"manager": [{"person": {"name": "Ernesto Valverde"}, "photos": {"003": {"64x64": "https://x/m.png"}}}],
                     "starts": [{"shirt_number": 1, "status": "start", "position": 1, "captain": False,
                                 "photos": {"003": {"64x64": "https://x/1.png"}}},
                                {"shirt_number": 9, "status": "start", "position": 11, "captain": True,
                                 "photos": {"003": {"64x64": "https://x/9.png"}}}],
                     "subs": [{"shirt_number": 17, "status": "sub", "position": 17, "captain": False}]},
            "away": {"manager": [], "starts": [], "subs": []},
        },
    }


def test_ids_and_season_labels():
    assert local_match_id(501) == 6_000_000_501
    assert local_team_id(2) == 60_000_002
    assert season_path_label("2019_20") == "2019-20"
    assert not has_match_pages("2022_23") and has_match_pages("2023_24")


def test_fixture_row_has_referee_venue_and_london_time():
    row = LaLigaProvider(140, "la_liga").normalize_fixture_record(_fixture())
    assert row["status"] == "COMPLETED" and (row["home_score"], row["away_score"]) == (1.0, 1.0)
    assert row["referee_name"] == "Víctor García Verdura"
    assert row["ground_name"] == "Estadio San Mamés" and row["time_label"] == "15:15 GMT"
    assert row["home_id"] == 60_000_001 and row["home_name"] == "Athletic Club"


def test_unfixed_kickoff_has_no_time_and_unplayed_has_no_score():
    row = LaLigaProvider(140, "la_liga").normalize_fixture_record(_fixture("PreMatch", "2027-01-10T00:00:00+01:00", None))
    assert row["time_label"] == "" and row["status"] == "UPCOMING" and row["home_score"] is None


def test_gameweek_refresh_rules():
    finished = {"fetched_at": "2020-01-01T00:00:00+00:00", "matches": [_fixture()]}
    assert not _needs_refresh(finished, NOW)  # a finished gameweek is read once
    soon = {"fetched_at": NOW.isoformat(), "matches": [_fixture("PreMatch", "2026-12-12T21:00:00+01:00", None)]}
    assert _needs_refresh(soon, NOW)  # next kick-off within 10 days
    later = {"fetched_at": NOW.isoformat(), "matches": [_fixture("PreMatch", "2027-03-01T21:00:00+01:00", None)]}
    assert not _needs_refresh(later, NOW)
    assert _needs_refresh({**later, "fetched_at": (NOW - timedelta(days=2)).isoformat()}, NOW)  # older than 24h
    postponed = {"fetched_at": NOW.isoformat(), "matches": [_fixture("Postponed", "2026-10-01T21:00:00+02:00", None)]}
    assert not _needs_refresh(postponed, NOW)  # a past postponed match does not refetch on every run


def test_people_and_player_stats():
    people = laliga_people(_page())
    assert people["home"]["photos"]["9"] == "https://x/9.png" and "9" in people["home"]["captains"]
    assert people["home"]["roles"] == {"1": "G"}
    assert people["home"]["coaches"][0]["name"] == "Ernesto Valverde"
    payload = player_stats_from_espn({"home_id": 60_000_001, "away_id": 60_000_002}, _espn(), people)
    by_id = {p["player_id"]: p for p in payload["data"]}
    assert by_id["12"]["minutes_played"] == 70 and by_id["12"]["captain"] and by_id["12"]["shooting"]["goals"] == 1
    assert by_id["13"]["minutes_played"] == 20 and by_id["13"]["position"] is None  # bench: no named position
    assert by_id["11"]["position"] == "G" and by_id["11"]["team_id"] == "60000001"
    assert payload["coaches"] == {"60000001": "Ernesto Valverde"}


def test_team_stats_and_totals_prefer_opta_and_fill_missing_counts():
    stats = team_stats_payload(_page(), _espn())
    assert stats["home"]["corners"] == 6 and stats["away"]["red_cards"] == 1 and stats["home"]["red_cards"] == 0
    assert stats["home"]["pass_accuracy"] == 85.0 and stats["home"]["expected_goals"] is None
    assert team_stats_payload(None, _espn())["home"]["corners"] == 6  # ESPN before 2023/24
    totals = match_totals(_page(), _espn())
    assert totals["total_corners"] == 8 and totals["total_throws"] == 40
    assert totals["total_red_cards"] == 1 and totals["total_cards"] == 3
    assert "total_throws" not in match_totals(None, _espn())  # ESPN has no throw-ins


def test_match_page_uses_opta_categories_without_xg():
    match = {"match_id": 6_000_000_501, "home_id": 60_000_001, "away_id": 60_000_002, "home_name": "Athletic Club",
             "away_name": "Real Madrid", "home_score": 1, "away_score": 1, "kickoff_label": "", "ground_name": "San Mamés",
             "referee_name": "Víctor García Verdura"}
    result = build_laliga_match_details(match, {"match": _page()}, {"summary": _espn()}, [])
    labels = [item["label"] for cat in result["team_stats"] for item in cat["items"]]
    assert "Toplam Taç" in labels and not any("xG" in label for label in labels)
    home = result["lineups"][0]
    assert home["formation"] == "4-2-3-1" and home["coaches"][0]["name"] == "Ernesto Valverde"
    assert next(p for p in home["starters"] if p["shirt"] == 9)["captain"]
    assert result["metadata"]["referee"] == "Víctor García Verdura"


def test_day_only_kickoff_has_no_time_label_and_pairs_within_the_day():
    from src.ingest.espn_soccer import PairingFixture, pair_events

    day_only = {**_fixture(time=None), "date": "2026-04-05T00:00:00+00:00"}
    row = LaLigaProvider(140, "la_liga").normalize_fixture_record(day_only)
    assert row["time_label"] == "" and row["match_date"] == "2026-04-05"
    fixture = PairingFixture(1, datetime(2026, 4, 5, tzinfo=timezone.utc), "Athletic Club", "Real Madrid", 1, 1, timed=False)
    event = {"id": "77", "date": "2026-04-05T19:00Z", "home": "Athletic Club", "away": "Real Madrid", "home_score": "1", "away_score": "1"}
    assert pair_events([fixture], [event]) == {1: "77"}
    assert pair_events([PairingFixture(1, fixture.kickoff, "Athletic Club", "Real Madrid", 1, 1)], [event]) == {}


def test_rearranged_match_does_not_hold_the_current_week():
    """A gameweek-8 match moved into December stays listed in week 8, but the current week is the one being played,
    and the next match is tonight's, not the rearranged one."""
    from unittest import mock

    from fastapi.testclient import TestClient

    from src.api.routes import fixtures as fixtures_route
    from src.api.server import app

    class Row(dict):
        def __missing__(self, key):
            return None

    today = datetime.now(timezone.utc).date()

    def row(match_id, gw, day, played):
        return Row(match_id=match_id, gameweek=gw, match_date=day.isoformat(), kickoff_label=day.strftime("%a %d %b %Y"),
                   home_id=60_000_000 + match_id, away_id=61_000_000 + match_id, home_name=f"H{match_id}", away_name=f"A{match_id}",
                   home_score=1.0 if played else None, away_score=0.0 if played else None,
                   status="COMPLETED" if played else "UPCOMING", season="2026_27", stage="league", kickoff_millis=None)

    old = today - timedelta(days=60)
    rows = [row(1, 8, old, True), row(2, 8, old, True), row(3, 8, today + timedelta(days=2), False),  # rearranged
            row(4, 15, today - timedelta(days=1), True), row(5, 15, today, False), row(6, 16, today + timedelta(days=5), False)]
    with mock.patch.object(fixtures_route, "get_all_grouped_fixtures", return_value=rows):
        body = TestClient(app).get("/api/fixtures/grouped?season=2026_27&competition=la_liga").json()
    assert body["current_gameweek"] == 15
    assert body["next_match"]["match_id"] == 5


def test_transfermarkt_matches_laliga_short_names():
    from src.ingest.fetch_transfermarkt_league import match_clubs

    def club(tm_id, name):
        return {"tm_club_id": tm_id, "tm_name": name, "name": name}

    clubs = [club(1, "Racing Santander"), club(2, "Real Madrid"), club(3, "Real Sociedad"), club(4, "RCD Espanyol Barcelona"), club(5, "FC Barcelona")]
    teams = {10: "R. Racing Club", 11: "Real Madrid", 12: "Real Sociedad", 13: "RCD Espanyol de Barcelona", 14: "FC Barcelona"}
    assert match_clubs(clubs, teams) == {1: 10, 2: 11, 3: 12, 4: 13, 5: 14}
