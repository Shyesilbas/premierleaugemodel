"""Offline tests for the UEFA match statistics feed, the readers built on it, and the stored TheStatsAPI loaders (no network)."""

import sqlite3
from unittest import mock

from src.api.uefa_match_details import apply_statsapi_payloads, apply_uefa_stats, build_statsapi_team_stats
from src.db.database import ensure_external_payload_tables
from src.ingest import sync_uefa_match_stats as uefa
from src.ingest.club_names import club_similarity, normalize_club
from src.ingest.statsapi_store import team_totals

STATS = {
    "overview": {
        "ball_possession": {"all": {"home": 47, "away": 53}},
        "expected_goals": {"all": {"home": 2.14, "away": 0.78}},
        "total_shots": {"all": {"home": 23, "away": 12}},
        "shots_on_target": {"all": {"home": 10, "away": 2}},
        "goalkeeper_saves": {"all": {"home": 2, "away": 9}},
        "corner_kicks": {"all": {"home": 4, "away": 4}},
        "fouls": {"all": {"home": 8, "away": 10}},
        "yellow_cards": {"all": {"home": 1, "away": 2}},
        "red_cards": {"all": {"home": 0, "away": 0}},
    },
    "passes": {"throw_ins": {"all": {"home": 13, "away": 15}}},
}


def test_club_names_from_both_providers_resolve_to_the_same_club():
    assert normalize_club("Man Utd") == normalize_club("Manchester United")
    assert club_similarity("Atleti", "Atlético Madrid") == 1.0
    assert club_similarity("PSV", "PSV Eindhoven") >= 0.95
    assert club_similarity("Club Brugge", "Club Brugge KV") >= 0.95
    assert club_similarity("B. Dortmund", "Borussia Dortmund") == 1.0
    assert club_similarity("Rennes", "Stade Rennais") == 1.0
    assert club_similarity("FC København", "Copenhagen") == 1.0
    assert normalize_club("FC København") == "kobenhavn"  # not "kbenhavn": the slashed o is transliterated
    assert club_similarity("Maccabi Tel Aviv", "M. Tel-Aviv") == 1.0
    assert club_similarity("H. Beer-Sheva", "Hapoel Be'er Sheva") == 1.0
    assert club_similarity("Union SG", "Royale Union Saint-Gilloise") == 1.0
    assert club_similarity("Lille", "Galatasaray") < 0.5


def test_team_totals_use_the_legacy_match_columns():
    totals = team_totals(STATS)
    assert totals["total_corners"] == 8 and totals["total_shots"] == 35 and totals["total_saves"] == 11
    assert totals["total_cards"] == 3 and totals["total_fouls"] == 18 and totals["total_throws"] == 28
    assert totals["home_xg"] == 2.14 and totals["total_xg"] == 2.92


def test_team_stats_skip_missing_values_instead_of_inventing_them():
    categories = {c["category"]: c["items"] for c in build_statsapi_team_stats(STATS)}
    labels = {i["label"]: (i["home"], i["away"]) for items in categories.values() for i in items}
    assert labels["Topa Sahip Olma"] == (47, 53) and labels["Korner"] == (4, 4)
    assert "Toplam Pas" not in labels and "Düello Kazanma" not in labels


def test_overlay_attaches_ratings_by_shirt_number_and_formation():
    match = {"home_id": 10, "away_id": 20, "home_score": 1.0, "away_score": 0.0}
    result = {
        "metadata": {},
        "lineups": [
            {"team_id": 10, "formation": "4-3-3", "team_ratings": None,
             "starters": [{"id": 111, "name": "Home Keeper", "shirt": 1, "position": "G", "photo_url": None, "rating": None}], "substitutes": []},
            {"team_id": 20, "formation": "4-4-2", "team_ratings": None, "starters": [], "substitutes": []},
        ],
        "team_stats": [], "player_stats": {"home": [], "away": []}, "odds": [],
    }
    payloads = {
        "stats": {"data": STATS},
        "lineups": {"data": {"home": {"formation": "4-2-3-1", "starting_xi": [{"id": "pl_1", "jersey_number": 1}], "substitutes": []}, "away": {}}},
        "player_stats": {"data": [{"player_id": "pl_1", "rating": 7.4, "played": True, "minutes_played": 90, "goalkeeping": {"saves": 2}}]},
    }
    out = apply_statsapi_payloads(result, payloads, match, odds=[])

    home = out["lineups"][0]
    assert home["formation"] == "4-2-3-1" and home["starters"][0]["rating"] == 7.8
    assert home["team_ratings"]["overall"] == 7.8 and out["lineups"][1]["team_ratings"] is None
    assert out["player_stats"]["home"][0]["saves"] == 2 and out["metadata"]["home_xg"] == 2.14


def test_payload_tables_are_created_idempotently():
    conn = sqlite3.connect(":memory:")
    ensure_external_payload_tables(conn)
    ensure_external_payload_tables(conn)
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"external_match_payloads", "external_competition_payloads"} <= names


def test_unrecorded_stats_do_not_break_totals():
    # The provider sends {"all": null} for a statistic it did not record.
    stats = {"overview": {"corner_kicks": {"all": None}, "fouls": {"all": {"home": 8, "away": 10}}, "goalkeeper_saves": None}}
    totals = team_totals(stats)
    assert totals["total_corners"] is None and totals["total_saves"] is None and totals["total_fouls"] == 18



# ---------------------------------------------------------------------------
# UEFA feeds -> compact payloads
# ---------------------------------------------------------------------------

def _stats(**values):
    return [{"name": k, "value": str(v)} for k, v in values.items()]


TEAM_FEED = [
    {"teamId": "52280", "statistics": _stats(ball_possession=58, attempts=14, attempts_on_target=6, corners=5, saves=2,
                                             fouls_committed=9, yellow_cards=1, red_cards=0, throw_ins=20, distance_covered="112.4")},
    {"teamId": "50138", "statistics": _stats(ball_possession=42, attempts=5, attempts_on_target=2, corners=3, saves=4,
                                             fouls_committed=11, yellow_cards=2, red_cards=0, throw_ins=18, distance_covered="109.9")},
]
PLAYER_FEED = [
    {"playerId": "9", "teamId": "52280", "statistics": _stats(minutes_played_official=90, goals=2, assists=1, attempts=4,
                                                               attempts_on_target=3, passes_attempted=30, passes_completed=25,
                                                               yellow_cards=1, top_speed="33.1") + [{"name": "player_heatmap_105x69", "value": [1, 2]}]},
    {"playerId": "2", "teamId": "52280", "statistics": _stats(minutes_played_official=0)},
]
LINEUP_FEED = {
    "homeTeam": {"team": {"id": "52280"}, "coaches": [{"person": {"translations": {"name": {"EN": "Mikel Arteta"}}}}],
                 "field": [{"jerseyNumber": 9, "player": {"id": "9", "internationalName": "Striker", "fieldPosition": "FORWARD", "age": "24",
                                                          "countryCode": "ENG", "imageUrl": "https://img/9.jpg"}}],
                 "bench": [{"jerseyNumber": 22, "player": {"id": "2", "internationalName": "Bench Guy", "fieldPosition": "DEFENDER", "age": "31"}},
                           {"jerseyNumber": 30, "player": {"id": "30", "internationalName": "Third Keeper", "fieldPosition": "GOALKEEPER"}}]},
    "awayTeam": {"team": {"id": "50138"}, "coaches": [], "field": [], "bench": []},
}


def test_team_stats_are_numbers_per_side_and_missing_sides_give_nothing():
    team = uefa.compact_team_stats(TEAM_FEED, 52280, 50138)
    assert team["home"]["possession"] == 58 and team["away"]["shots"] == 5 and team["home"]["distance_km"] == 112.4
    assert team["home"]["key_passes"] is None  # not in the feed: left empty, never invented
    assert uefa.compact_team_stats(TEAM_FEED, 52280, 1) is None


def test_player_entries_join_lineup_names_and_keep_unused_substitutes():
    payload = uefa.player_entries(PLAYER_FEED, LINEUP_FEED)
    by_id = {e["player_id"]: e for e in payload["data"]}
    striker = by_id["9"]
    assert striker["player_name"] == "Striker" and striker["position"] == "F" and striker["shirt"] == 9 and striker["age"] == 24
    assert striker["started"] and striker["played"] and striker["minutes_played"] == 90
    assert striker["shooting"]["goals"] == 2 and striker["passing"]["assists"] == 1 and striker["general"]["yellow_cards"] == 1
    assert striker["physical"]["top_speed_kmh"] == 33.1 and striker["rating"] is None
    assert not by_id["2"]["played"] and not by_id["2"]["started"]
    assert by_id["30"]["player_name"] == "Third Keeper" and not by_id["30"]["played"]  # in the lineup, not in the stats feed
    assert payload["coaches"] == {"52280": "Mikel Arteta"}


def test_match_totals_fill_the_legacy_columns_without_xg():
    totals = uefa.match_totals(uefa.compact_team_stats(TEAM_FEED, 52280, 50138))
    assert totals["total_corners"] == 8 and totals["total_shots"] == 19 and totals["total_saves"] == 6
    assert totals["total_cards"] == 3 and totals["total_fouls"] == 20 and totals["total_throws"] == 38
    assert "total_xg" not in totals


def _matches_db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        "CREATE TABLE matches (match_id INTEGER PRIMARY KEY, competition_id INT, season TEXT, gameweek INT, match_date TEXT, kickoff_label TEXT,"
        " home_id INT, home_name TEXT, home_score REAL, away_id INT, away_name TEXT, away_score REAL, status TEXT,"
        " home_won_corners REAL, away_won_corners REAL, total_corners REAL, home_total_throws REAL, away_total_throws REAL, total_throws REAL,"
        " total_shots REAL, total_shots_ontarget REAL, total_saves REAL, home_total_yel_card REAL, away_total_yel_card REAL,"
        " total_yellow_cards REAL, home_total_red_card REAL, away_total_red_card REAL, total_red_cards REAL, total_cards REAL, total_fouls REAL);"
    )
    ensure_external_payload_tables(conn)
    conn.execute("INSERT INTO matches (match_id, competition_id, season, gameweek, match_date, kickoff_label, home_id, home_name, home_score,"
                 " away_id, away_name, away_score, status) VALUES (1, 2, '2026_27', 1, '2026-09-08', 'Tue', 52280, 'Arsenal', 2, 50138, 'Inter', 1, 'COMPLETED')")
    return conn


def _fake_get(session, url):
    if "team-statistics" in url:
        return TEAM_FEED
    if "player-statistics" in url:
        return PLAYER_FEED
    return LINEUP_FEED


def test_sync_stores_both_payloads_once_and_names_the_match():
    conn = _matches_db()
    conn.execute("INSERT INTO matches (match_id, competition_id, season, gameweek, match_date, home_id, home_name, away_id, away_name, status)"
                 " VALUES (2, 2, '2026_27', 2, '2026-12-09', 52280, 'Arsenal', 50138, 'Inter', 'UPCOMING')")
    stored = []
    with mock.patch.object(uefa, "_get", _fake_get), mock.patch.object(uefa, "write_json"):
        counts = uefa.sync_match_stats(conn, "champions_league", 2, "2026_27", session=mock.Mock(), stored_matches=stored)
        again = uefa.sync_match_stats(conn, "champions_league", 2, "2026_27", session=mock.Mock())
    assert counts == {"finished": 1, "wanted": 1, "stored": 1, "unpublished": 0} and stored == ["Arsenal 2 - 1 Inter"]
    assert again["wanted"] == 0  # resumable: stored matches are skipped
    kinds = {r[0] for r in conn.execute("SELECT kind FROM external_match_payloads WHERE provider = 'UEFA'")}
    assert kinds == {"team_stats", "player_stats"}
    assert conn.execute("SELECT total_corners FROM matches WHERE match_id = 1").fetchone()[0] == 8
    assert uefa.missing_player_stats(conn, 2, "2026_27") == 0


def test_unpublished_statistics_are_counted_not_stored():
    conn = _matches_db()
    with mock.patch.object(uefa, "_get", return_value=None), mock.patch.object(uefa, "write_json"):
        counts = uefa.sync_match_stats(conn, "champions_league", 2, "2026_27", session=mock.Mock())
    assert counts["unpublished"] == 1 and counts["stored"] == 0
    assert uefa.missing_player_stats(conn, 2, "2026_27") == 1


def test_uefa_cup_sync_reports_matches_still_waiting_for_statistics():
    from contextlib import ExitStack

    from src.ingest import sync_competition, sync_competition_data

    conn = _matches_db()

    def fake_sync(conn, key, comp_id, season, stored_matches=None, **kwargs):
        stored_matches.append("Arsenal 2 - 1 Inter")
        return {}

    with ExitStack() as stack:
        stack.enter_context(mock.patch("src.db.database.init_db"))
        stack.enter_context(mock.patch("src.db.database.get_db", return_value=conn))
        stack.enter_context(mock.patch.object(sync_competition_data, "sync_competition_season", return_value=4))
        stack.enter_context(mock.patch.object(uefa, "sync_match_stats", side_effect=fake_sync))
        result = sync_competition.sync_uefa_cup("champions_league", "2026_27")
    assert result["matches"] == ["4 maç güncellendi", "Arsenal 2 - 1 Inter"] and result["failed_downloads"] == 0
    assert result["warnings"] == ["1 oynanmış maçın istatistikleri UEFA tarafından henüz yayımlanmadı; daha sonra tekrar deneyin."]


# ---------------------------------------------------------------------------
# Readers on the stored UEFA payloads
# ---------------------------------------------------------------------------

def _squad_db():
    conn = _matches_db()
    with mock.patch.object(uefa, "_get", _fake_get), mock.patch.object(uefa, "write_json"):
        uefa.sync_match_stats(conn, "champions_league", 2, "2026_27", session=mock.Mock())
    return conn


def test_squad_profile_lists_matchday_squads_with_season_totals():
    from src.api.competition_squads import build_squad_profile
    squad, market_value, _ = build_squad_profile(_squad_db(), 2, "2026_27", 52280, "Arsenal")

    by_name = {p["name"]: p for p in squad}
    assert set(by_name) == {"Striker", "Bench Guy", "Third Keeper"}
    striker = by_name["Striker"]
    assert striker["goals"] == 2 and striker["assists"] == 1 and striker["yellow_cards"] == 1 and striker["avg_rating"] == 9.2
    assert striker["photo_url"] == "https://img/9.jpg" and striker["shirt"] == 9
    assert by_name["Bench Guy"]["appearances"] == 0
    assert market_value is None  # UEFA publishes no market values


def test_unsynced_club_returns_nothing():
    from src.api.competition_squads import build_squad_profile
    assert build_squad_profile(_squad_db(), 2, "2026_27", 1, "Totally Different FC") == ([], None, None)


def test_player_directory_and_profile_come_from_the_same_payloads():
    from src.api.competition_squads import build_player_profile, list_squad_players
    conn = _squad_db()

    listing = list_squad_players(conn, 2, "2026_27", None, "strik", 10)
    assert listing["total"] == 1 and listing["players"][0]["teamId"] == 52280

    profile = build_player_profile(conn, 2, "2026_27", "9")
    assert profile["season_stats"]["goals"] == 2 and profile["matches"][0]["opponent_name"] == "Inter"
    assert profile["player"]["photo_url"] == "https://img/9.jpg" and profile["player"]["market_value"] is None
    assert build_player_profile(conn, 2, "2026_27", "404") is None


def test_competition_stats_use_uefa_team_stats_and_logos():
    from src.api.competition_stats import build_competition_stats

    conn = _squad_db()
    conn.executescript(
        "ALTER TABLE matches ADD COLUMN stage TEXT; ALTER TABLE matches ADD COLUMN home_abbr TEXT; ALTER TABLE matches ADD COLUMN away_abbr TEXT;"
        "ALTER TABLE matches ADD COLUMN home_logo TEXT; ALTER TABLE matches ADD COLUMN away_logo TEXT;"
        "UPDATE matches SET stage = 'league', home_abbr = 'ARS', away_abbr = 'INT', home_logo = 'https://img/ars.png', away_logo = 'https://img/int.png';"
    )
    result = build_competition_stats(conn, 2, "2026_27", "season", None)

    assert result["gameweeks"] == [1] and result["matches_in_scope"] == 1
    attack = {row["team"]["name"]: row for row in result["attack"]}
    assert attack["Arsenal"]["shots"] == 14 and attack["Arsenal"]["team"]["badge"] == "https://img/ars.png"


def test_managers_come_from_the_latest_lineup():
    from src.api.competition_squads import club_managers
    assert club_managers(_squad_db(), 2, "2026_27") == {52280: "Mikel Arteta"}


def test_match_page_gets_uefa_team_stats_and_player_rows():
    match = {"home_id": 52280, "away_id": 50138, "home_score": 2.0, "away_score": 1.0}
    result = {
        "metadata": {"stats_source": "UEFA olay akışı"},
        "lineups": [
            {"team_id": 52280, "starters": [{"id": 9, "name": "Striker", "shirt": 9, "position": "F", "photo_url": None}],
             "substitutes": [{"id": 2, "name": "Bench Guy", "shirt": 22, "position": "D", "photo_url": None}]},
            {"team_id": 50138, "starters": [], "substitutes": []},
        ],
        "team_stats": [{"category": "Olaylardan", "items": []}], "player_stats": {"home": [], "away": []},
    }
    payloads = {"team_stats": uefa.compact_team_stats(TEAM_FEED, 52280, 50138), "player_stats": uefa.player_entries(PLAYER_FEED, LINEUP_FEED)}
    out = apply_uefa_stats(result, payloads, match)

    labels = {i["label"]: (i["home"], i["away"]) for c in out["team_stats"] for i in c["items"]}
    assert labels["Topa Sahip Olma"] == (58, 42) and labels["Kat Edilen Mesafe"] == (112.4, 109.9)
    assert "Kilit Pas" not in labels and out["metadata"]["stats_source"] == "UEFA maç istatistikleri"
    rows = out["player_stats"]["home"]
    assert [r["name"] for r in rows] == ["Striker"]  # the unused substitute gets no row
    assert rows[0]["goals"] == 2 and rows[0]["top_speed_kmh"] == 33.1 and rows[0]["rating"] == 9.2
