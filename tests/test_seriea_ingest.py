"""Offline tests of the Serie A provider, Lega statistics mapping, derived payloads, referees and the match page builder."""

from src.api.seriea_match_details import XG_LABEL, build_seriea_match_details
from src.ingest.derived_payloads import lega_expected_goals, lega_opta_sides, lega_people, player_stats_from_espn, seriea_team_stats_payload
from src.ingest.providers.legaseriea import (
    LegaSerieAProvider,
    local_match_id,
    local_team_id,
    season_name,
    trim_lineups,
    trim_season,
)
from src.ingest.sync_laliga_match_data import match_totals
from src.ingest.transfermarkt_referees import pair_referees, parse_matchday

MILAN = "serie-a::Football_Team::d0867ddf777c41789ca282b8276002b0"
PARMA = "serie-a::Football_Team::3294993c79b14d918ccdc78da0fb90c5"
MATCH = "serie-a::Football_Match::e9198b54481f4bed9b9d4b3ddd6302ae"


def _raw_match(match_id=MATCH, stage="main", index=15, status="FINISHED", unknown=False, scores=(1, 0)):
    return {
        "matchId": match_id, "status": status, "matchDateUtc": "2026-12-06T19:45:00Z", "isUnknownKickOffTime": unknown,
        "providerHomeScore": scores[0] if scores else None, "providerAwayScore": scores[1] if scores else None,
        "home": {"teamId": MILAN, "shortName": "Milan", "acronymName": "MIL", "imagery": {"teamLogo": "clubLogos/milan.webp"}},
        "away": {"teamId": PARMA, "shortName": "Parma", "acronymName": "PAR", "imagery": {}},
        "stadiumName": "GIUSEPPE MEAZZA", "cityName": "Milano",
        "matchSet": {"stageId": stage, "index": index, "name": f"Matchday {index}", "shortName": f"Matchday {index}"},
    }


def _page(season="2026_27", **overrides):
    home = {"corners": 11, "throw-ins": 20, "shots": 19, "shots-on-goal": 4, "possession-perc": 64, "total-passes": 620,
            "passes-completed": 560, "fouls": 9, "yellow-cards": 0, "red-cards": 0, "saves": 0, "expected-goals": 1.694,
            "offsides": 1, "tackles-total": 36}
    away = {"corners": 0, "throw-ins": 15, "shots": 4, "shots-on-goal": 0, "possession-perc": 36, "total-passes": 361,
            "passes-completed": 290, "fouls": 11, "yellow-cards": 2, "red-cards": 1, "saves": 4, "expected-goals": 0.735,
            "offsides": 1, "tackles-total": 31}
    home.update(overrides.get("home", {}))
    away.update(overrides.get("away", {}))
    lineups = trim_lineups({
        "home": {"tacticalFormation": "3-4-2-1",
                 "staff": [{"role": 101, "shortName": "Ruben Amorim"}, {"role": 102, "shortName": "Assistant"}],
                 "fielded": [{"bibNumber": "16", "role": 1, "shortName": "Mike Maignan", "isCaptain": False, "nationality": "France", "events": []},
                             {"bibNumber": "9", "role": 4, "shortName": "Striker", "isCaptain": True, "nationality": "Italy",
                              "events": [{"type": "substitution-out", "time": 70, "additionalTime": 0}]}],
                 "benched": [{"bibNumber": "17", "role": 3, "shortName": "Sub", "isCaptain": False, "nationality": "Spain",
                              "events": [{"type": "substitution-in", "time": 70}]}]},
        "away": {"tacticalFormation": "4-3-3", "staff": [], "fielded": [], "benched": []},
    })
    return {"id": MATCH, "season": season, "teamstats": {"home": home, "away": away}, "lineups": lineups}


def _espn():
    return {
        "rosters": [
            {"homeAway": "home", "players": [
                {"id": "11", "name": "Mike Maignan", "jersey": "16", "starter": True, "position": "G", "stats": {"saves": "0"}},
                {"id": "12", "name": "Striker", "jersey": "9", "starter": True, "position": "F", "stats": {"totalGoals": "1"}},
                {"id": "13", "name": "Sub", "jersey": "17", "starter": False, "subbedIn": True, "position": "SUB", "stats": {}},
            ]},
            {"homeAway": "away", "players": [{"id": "21", "name": "Away Keeper", "jersey": "1", "starter": True, "position": "G", "stats": {}}]},
        ],
        "events": [{"type": "substitution", "clock": "70'", "participants": [{"id": "13"}, {"id": "12"}], "team_id": "100"}],
        "competitors": [{"team_id": "100", "homeAway": "home"}, {"team_id": "200", "homeAway": "away"}],
        "teams": [{"homeAway": "home", "statistics": {"wonCorners": "11", "totalShots": "19", "totalPasses": "600", "accuratePasses": "540"}},
                  {"homeAway": "away", "statistics": {"wonCorners": "0", "totalShots": "4", "totalPasses": "350", "accuratePasses": "280"}}],
        "referee": "Daniele Doveri",
    }


def test_ids_are_stable_and_in_their_own_range():
    assert local_match_id(MATCH) == local_match_id("e9198b54481f4bed9b9d4b3ddd6302ae")
    assert 7_000_000_000 <= local_match_id(MATCH) < 8_000_000_000
    assert 70_000_000 <= local_team_id(MILAN) < 80_000_000
    assert season_name("2019_20") == "2019/2020"


def test_season_keeps_the_league_stage_and_reads_the_matchday():
    other = _raw_match("serie-a::Football_Match::ff", stage="playoff", index=39)
    season = trim_season([_raw_match(), _raw_match("serie-a::Football_Match::aa"), other], "2022_23", "sid")
    assert [m["id"] for m in season["matches"]] == [MATCH, "serie-a::Football_Match::aa"]  # the relegation play-off is dropped
    assert season["matches"][0]["week"] == 15 and season["matches"][0]["venue"] == "Giuseppe Meazza"


def test_fixture_row_and_unknown_kickoff():
    provider = LegaSerieAProvider(135, "serie_a")
    row = provider.normalize_fixture_record(trim_season([_raw_match()], "2026_27", "sid")["matches"][0])
    assert row["status"] == "COMPLETED" and (row["home_score"], row["away_score"]) == (1.0, 0.0)
    assert row["time_label"] == "19:45 GMT" and row["home_name"] == "Milan" and row["home_id"] == local_team_id(MILAN)
    assert row["home_logo"] == "https://media-sdp.legaseriea.it/clubLogos/milan.webp" and row["referee_name"] is None
    upcoming = trim_season([_raw_match(status="UPCOMING", unknown=True, scores=None)], "2026_27", "sid")["matches"][0]
    row = provider.normalize_fixture_record(upcoming)
    assert row["time_label"] == "" and row["status"] == "UPCOMING" and row["home_score"] is None


def test_lega_statistics_map_to_opta_keys_with_season_gates():
    sides = lega_opta_sides(_page())
    assert sides["home"]["won_corners"] == 11 and sides["away"]["total_red_card"] == 1 and sides["home"]["total_throws"] == 20
    assert lega_expected_goals(_page()) == {"home": 1.694, "away": 0.735}
    old = _page("2021_22", home={"total-passes": 0, "throw-ins": 0, "expected-goals": 0}, away={"total-passes": 0, "throw-ins": 0, "expected-goals": 0})
    old_sides = lega_opta_sides(old)
    assert "total_pass" not in old_sides["home"] and "total_throws" not in old_sides["home"]  # 0-0: not recorded then
    assert old_sides["home"]["won_corners"] == 11 and lega_expected_goals(old) is None
    assert "total_throws" not in lega_opta_sides(_page("2022_23"))["home"]  # throw-ins only from 2023/24


def test_team_stats_and_totals_fall_back_to_espn_for_what_lega_did_not_record():
    old = _page("2021_22", home={"total-passes": 0, "passes-completed": 0}, away={"total-passes": 0, "passes-completed": 0})
    stats = seriea_team_stats_payload(old, _espn())
    assert stats["home"]["passes"] == 600 and stats["home"]["corners"] == 11  # passes from ESPN, corners from Lega
    assert stats["home"]["expected_goals"] is None and seriea_team_stats_payload(_page(), _espn())["away"]["expected_goals"] == 0.735
    totals = match_totals({"stats": lega_opta_sides(old)}, _espn(), missing_is_zero=False)
    assert totals["total_corners"] == 11 and "total_throws" not in totals
    assert totals["total_red_cards"] == 1 and totals["total_cards"] == 3


def test_people_and_player_stats_carry_role_captain_and_nationality():
    people = lega_people(_page())
    assert people["home"]["roles"] == {"16": "G", "9": "F", "17": "M"} and "9" in people["home"]["captains"]
    assert people["home"]["coaches"][0]["name"] == "Ruben Amorim" and people["home"]["formation"] == "3-4-2-1"
    payload = player_stats_from_espn({"home_id": 1, "away_id": 2}, _espn(), people)
    by_id = {p["player_id"]: p for p in payload["data"]}
    assert by_id["13"]["position"] == "M" and by_id["13"]["country"] == "Spain" and by_id["13"]["minutes_played"] == 20
    assert by_id["12"]["captain"] and payload["coaches"] == {"1": "Ruben Amorim"}


def test_match_page_shows_lega_xg_and_only_rows_lega_collects():
    match = {"match_id": local_match_id(MATCH), "home_id": 1, "away_id": 2, "home_name": "Milan", "away_name": "Parma",
             "home_score": 1, "away_score": 0, "kickoff_label": "", "ground_name": "Giuseppe Meazza", "referee_name": ""}
    result = build_seriea_match_details(match, {"match": _page()}, {"summary": _espn()}, [])
    labels = [item["label"] for cat in result["team_stats"] for item in cat["items"]]
    assert labels[0] == XG_LABEL and "Toplam Taç" in labels
    assert "Pas Arası (Interception)" not in labels and "PPDA (Pres Baskı İndeksi)" not in labels
    assert result["metadata"]["home_xg"] == 1.694 and result["metadata"]["referee"] == "Daniele Doveri"
    home = result["lineups"][0]
    assert home["formation"] == "3-4-2-1" and next(p for p in home["starters"] if p["shirt"] == 16)["country"] == "France"


def test_transfermarkt_matchday_referees_pair_by_club_names():
    box = ('<div class="box"><table><tr><td class="rechts hauptlink no-border-rechts hide-for-small spieltagsansicht-vereinsname">'
           '<a title="{hf}" href="/x">{h}</a></td><td class="hauptlink no-border-links no-border-rechts hide-for-small '
           'spieltagsansicht-vereinsname"><a title="{af}" href="/y">{a}</a></td></tr><tr><td><span>Referee: '
           '<a title="{r}" href="/r">{r}</a></span></td></tr></table></div>')
    page = (box.format(hf="Inter Milan", h="Inter", af="Hellas Verona", a="Verona", r="Davide Massa")
            + box.format(hf="AC Milan", h="AC Milan", af="US Lecce", a="Lecce", r="Marco Guida"))
    boxes = parse_matchday(page)
    assert [b["referee"] for b in boxes] == ["Davide Massa", "Marco Guida"]
    fixtures = [{"match_id": 1, "home_name": "Milan", "away_name": "Lecce"}, {"match_id": 2, "home_name": "Inter", "away_name": "Verona"}]
    assert pair_referees(boxes, fixtures) == {1: "Marco Guida", 2: "Davide Massa"}


def test_referee_spellings_from_two_sources_become_one():
    import sqlite3

    from src.ingest.sync_seriea_match_data import unify_referee_names

    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE matches (match_id INTEGER, competition_id INTEGER, referee_name TEXT)")
    names = ["Alberto Arena"] * 3 + ["Alberto Ruben Arena", "Maria Sole Ferrieri Caputi", "Maria Ferrieri Caputi", "Maria Ferrieri Caputi",
                                    "Marco Di Bello", "Marco Guida"]
    conn.executemany("INSERT INTO matches VALUES (?, 135, ?)", list(enumerate(names)))
    assert unify_referee_names(conn, 135) == 2
    rows = dict(conn.execute("SELECT referee_name, COUNT(*) FROM matches GROUP BY referee_name").fetchall())
    assert rows == {"Alberto Arena": 4, "Maria Ferrieri Caputi": 3, "Marco Di Bello": 1, "Marco Guida": 1}


def test_transfermarkt_matches_inter_once_milan_is_taken():
    from src.ingest.fetch_transfermarkt_league import match_clubs

    clubs = [{"tm_club_id": 1, "tm_name": "Inter Milan"}, {"tm_club_id": 2, "tm_name": "AC Milan"}, {"tm_club_id": 3, "tm_name": "Hellas Verona"}]
    assert match_clubs(clubs, {10: "Inter", 11: "Milan", 12: "Verona"}) == {1: 10, 2: 11, 3: 12}
