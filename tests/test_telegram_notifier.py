"""Unit tests for Telegram pre-match and weekly notification formatting/delivery."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from src.analytics import telegram_notifier


def test_read_recent_forecasts_filters_by_window_and_deduplicates_match_id(tmp_path):
    now = datetime(2026, 12, 3, 19, 15, tzinfo=timezone.utc)
    log_path = tmp_path / "1x2_forecast_log.jsonl"
    rows = [
        {
            "match_id": 1001,
            "home_name": "Old Match",
            "away_name": "Away",
            "kickoff_utc": (now + timedelta(minutes=45)).isoformat(),
            "prediction_made_at_utc": (now - timedelta(minutes=40)).isoformat(),
            "probabilities": [0.5, 0.25, 0.25],
            "lineup_confirmed": True,
        },
        {
            "match_id": 1002,
            "home_name": "Tottenham",
            "away_name": "Fulham",
            "kickoff_utc": (now + timedelta(minutes=45)).isoformat(),
            "prediction_made_at_utc": (now - timedelta(minutes=5)).isoformat(),
            "probabilities": [0.50, 0.25, 0.25],
            "lineup_confirmed": False,
        },
        {
            "match_id": 1002,
            "home_name": "Tottenham",
            "away_name": "Fulham",
            "kickoff_utc": (now + timedelta(minutes=45)).isoformat(),
            "prediction_made_at_utc": (now - timedelta(minutes=1)).isoformat(),
            "probabilities": [0.54, 0.23, 0.23],
            "lineup_confirmed": True,
        },
    ]
    log_path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    recent = telegram_notifier._read_recent_forecasts(log_path, since_minutes=15, now_utc=now)
    assert [r["match_id"] for r in recent] == [1002]
    assert recent[0]["lineup_confirmed"] is True
    assert recent[0]["probabilities"][0] == 0.54


def test_format_prematch_messages_renders_html_tsi_and_splits_long_slates():
    sample = {
        "match_id": 2001,
        "home_name": "Brighton & Hove",
        "away_name": "Arsenal",
        "kickoff_utc": "2026-12-03T20:00:00+00:00",
        "probabilities": [0.22, 0.26, 0.52],
        "lineup_confirmed": True,
        "goal_markets": {
            "over_1.5": {"probability": 0.81},
            "over_2.5": {"probability": 0.58},
            "btts": {"probability": 0.55},
        },
        "shots_prediction": {
            "expected_total": 26.4,
            "expected_home": 14.8,
            "expected_away": 11.6,
            "prob_over_24_5_pct": 61.2,
            "model_skill": "model",
        },
    }
    msgs = telegram_notifier.format_prematch_messages([sample])
    assert len(msgs) == 1
    assert "Brighton &amp; Hove vs Arsenal" in msgs[0]
    assert "03.12.2026 23:00 TSI" in msgs[0]
    assert "Resmi Ilk 11" in msgs[0]
    assert "2.5 Ust %58.0" in msgs[0]
    assert "Beklenen Sut: <b>26.4</b> (Ev 14.8 - Dep 11.6 | 24.5 Ust %61.2)" in msgs[0]

    # Force chunking across multiple messages when max_chars is tight
    chunked = telegram_notifier.format_prematch_messages([sample, sample, sample], max_chars=300)
    assert len(chunked) == 3


def test_format_prematch_messages_includes_official_starting_xis_and_formations(tmp_path):
    details = {
        "teams": [{"team": {"id": 21}}, {"team": {"id": 34}}],
        "teamLists": [
            {
                "teamId": 21,
                "formation": {"label": "4-2-3-1"},
                "lineup": [{"name": {"display": f"Spurs Player {i}"}} for i in range(1, 12)],
            },
            {
                "teamId": 34,
                "formation": {"label": "4-3-3"},
                "lineup": [{"name": {"display": f"Fulham Player {i}"}} for i in range(1, 12)],
            },
        ],
    }
    (tmp_path / "129052_details.json").write_text(json.dumps(details), encoding="utf-8")

    sample = {
        "match_id": 129052,
        "home_id": 21,
        "away_id": 34,
        "home_name": "Tottenham Hotspur",
        "away_name": "Fulham",
        "kickoff_utc": "2026-12-03T20:00:00+00:00",
        "probabilities": [0.49, 0.26, 0.25],
        "lineup_confirmed": True,
    }
    msgs = telegram_notifier.format_prematch_messages([sample], matches_raw_dir=tmp_path)
    assert len(msgs) == 1
    assert "<b>Tottenham Hotspur (4-2-3-1):</b> Spurs Player 1, Spurs Player 2" in msgs[0]
    assert "<b>Fulham (4-3-3):</b> Fulham Player 1, Fulham Player 2" in msgs[0]


def test_format_prematch_messages_includes_referee_and_team_shot_averages(tmp_path):
    import sqlite3

    import pandas as pd

    db_path = tmp_path / "football.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE matches (match_id INT, competition_id INT, status TEXT, referee_name TEXT, "
        "total_fouls REAL, total_cards REAL, total_yellow_cards REAL, total_red_cards REAL)"
    )
    conn.executemany(
        "INSERT INTO matches VALUES (?, 39, 'COMPLETED', ?, ?, ?, ?, ?)",
        [
            (1, "Michael Oliver", 22.0, 4.0, 4.0, 0.0),
            (2, "Michael Oliver", 20.0, 5.0, 4.0, 1.0),
        ],
    )
    conn.commit()
    conn.close()

    summary_path = tmp_path / "matches_summary_all.parquet"
    pd.DataFrame([
        {
            "season": "2026_27",
            "home_id": 21,
            "away_id": 99,
            "home_score": 2.0,
            "home_total_scoring_att": 16.0,
            "away_total_scoring_att": 8.0,
            "home_ontarget_scoring_att": 6.0,
            "away_ontarget_scoring_att": 2.0,
        },
        {
            "season": "2026_27",
            "home_id": 88,
            "away_id": 34,
            "home_score": 1.0,
            "home_total_scoring_att": 10.0,
            "away_total_scoring_att": 12.0,
            "home_ontarget_scoring_att": 3.0,
            "away_ontarget_scoring_att": 4.0,
        },
    ]).to_parquet(summary_path, index=False)

    details = {
        "matchOfficials": [{"role": "MAIN", "name": {"display": "Michael Oliver"}}],
    }
    (tmp_path / "129052_details.json").write_text(json.dumps(details), encoding="utf-8")

    sample = {
        "match_id": 129052,
        "season": "2026_27",
        "home_id": 21,
        "away_id": 34,
        "home_name": "Tottenham Hotspur",
        "away_name": "Fulham",
        "kickoff_utc": "2026-12-03T20:00:00+00:00",
        "probabilities": [0.49, 0.26, 0.25],
        "lineup_confirmed": True,
    }
    msgs = telegram_notifier.format_prematch_messages(
        [sample], matches_raw_dir=tmp_path, db_path=db_path, summary_path=summary_path
    )
    assert len(msgs) == 1
    assert "Sut Ort. (2026/27): Tottenham Hotspur 16.0 (6.0 isabet) | Fulham 12.0 (4.0 isabet)" in msgs[0]
    assert "Hakem: <b>Michael Oliver</b> (2 PL maci | Ort. 21.0 faul | 4.50 kart)" in msgs[0]


def test_format_result_messages_evaluates_1x2_goals_and_stats(tmp_path):
    import pandas as pd

    summary_path = tmp_path / "matches_summary_all.parquet"
    pd.DataFrame([
        {
            "match_id": 129052,
            "home_total_scoring_att": 15.0,
            "away_total_scoring_att": 9.0,
            "home_ontarget_scoring_att": 6.0,
            "away_ontarget_scoring_att": 3.0,
        }
    ]).to_parquet(summary_path, index=False)

    match = {
        "match_id": 129052,
        "home_name": "Tottenham Hotspur",
        "away_name": "Fulham",
        "home_score": 2.0,
        "away_score": 1.0,
        "total_shots": 24.0,
        "total_shots_ontarget": 9.0,
        "total_corners": 11.0,
        "home_won_corners": 7.0,
        "away_won_corners": 4.0,
        "total_throws": 32.0,
        "home_total_throws": 18.0,
        "away_total_throws": 14.0,
        "total_fouls": 22.0,
        "total_cards": 4.0,
    }
    forecast = {
        "match_id": 129052,
        "lineup_confirmed": True,
        "probabilities": [0.49, 0.26, 0.25],
        "goal_markets": {
            "over_2.5": {"probability": 0.58},
            "btts": {"probability": 0.42},
        },
    }
    msgs = telegram_notifier.format_result_messages([match], {129052: forecast}, summary_path=summary_path)
    assert len(msgs) == 1
    assert "<b>Tottenham Hotspur 2 - 1 Fulham</b> [MS]" in msgs[0]
    assert "Tahmin: <b>1 (Dogru)</b>" in msgs[0]
    assert "2.5 Ust %58.0 (Dogru)" in msgs[0]
    assert "KG Yok %58.0 (Yanlis)" in msgs[0]
    assert "- Sut: 15 (6 isabet) - 9 (3 isabet)" in msgs[0]
    assert "Korner 7-4 | Tac 18-14 | Faul 22 | Kart 4" in msgs[0]


def test_results_command_deduplicates_notified_match_ids(tmp_path, monkeypatch):
    import sqlite3

    db_path = tmp_path / "football.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE matches (match_id INT, competition_id INT, season TEXT, match_date TEXT, kickoff_label TEXT, "
        "home_name TEXT, away_name TEXT, home_score REAL, away_score REAL, status TEXT, "
        "total_shots REAL, total_shots_ontarget REAL, total_corners REAL, home_won_corners REAL, away_won_corners REAL, "
        "total_throws REAL, home_total_throws REAL, away_total_throws REAL, total_fouls REAL, total_cards REAL, referee_name TEXT)"
    )
    kickoff_label = datetime.now(timezone.utc).strftime("%a %d %b %Y, %H:%M GMT")
    conn.execute(
        "INSERT INTO matches VALUES (129052, 39, '2026_27', NULL, ?, 'Spurs', 'Fulham', 2, 1, 'COMPLETED', 20, 7, 9, 5, 4, 30, 16, 14, 18, 3, 'Oliver')",
        (kickoff_label,),
    )
    conn.commit()
    conn.close()

    state_path = tmp_path / "notified.json"
    log_path = tmp_path / "log.jsonl"
    sent = []
    monkeypatch.setattr(telegram_notifier, "send_telegram_message", lambda msg, **kw: sent.append(msg) or True)

    rc1 = telegram_notifier.main([
        "results", "--since-days", "3", "--db-path", str(db_path), "--log-path", str(log_path), "--state-path", str(state_path)
    ])
    rc2 = telegram_notifier.main([
        "results", "--since-days", "3", "--db-path", str(db_path), "--log-path", str(log_path), "--state-path", str(state_path)
    ])
    assert rc1 == 0 and rc2 == 0
    assert len(sent) == 1
    assert telegram_notifier._load_notified_result_ids(state_path) == {129052}


def test_format_weekly_message_summarizes_latest_group(tmp_path):
    scorecard = tmp_path / "scorecard.json"
    scorecard.write_text(
        json.dumps({
            "groups": [
                {
                    "artifact_sha256": "abcdef1234567890",
                    "matches": 42,
                    "accuracy": 0.5238,
                    "log_loss": 0.9812,
                    "multiclass_brier": 0.5841,
                    "rps": 0.1995,
                }
            ]
        }),
        encoding="utf-8",
    )
    msg = telegram_notifier.format_weekly_message(scorecard, retrained=True)
    assert "abcdef12" in msg
    assert "42" in msg
    assert "Isabet %52.4" in msg
    assert "LogLoss 0.9812" in msg
    assert "yeniden egitildi" in msg


def test_send_telegram_message_skips_without_credentials_and_sends_html(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    assert telegram_notifier.send_telegram_message("hello") is False

    sent_payloads = []

    class FakeResp:
        status_code = 200

    def fake_post(url, json=None, timeout=None):
        sent_payloads.append((url, json, timeout))
        return FakeResp()

    ok = telegram_notifier.send_telegram_message(
        "<b>Test</b>",
        bot_token="123:secret",
        chat_id="999888",
        post=fake_post,
    )
    assert ok is True
    assert len(sent_payloads) == 1
    assert sent_payloads[0][0] == "https://api.telegram.org/bot123:secret/sendMessage"
    assert sent_payloads[0][1]["chat_id"] == "999888"
    assert sent_payloads[0][1]["parse_mode"] == "HTML"


def test_a_national_league_is_notified_once_per_match_and_results_need_a_forecast(tmp_path, monkeypatch):
    import sqlite3

    db_path = tmp_path / "football.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE matches (match_id INT, competition_id INT, season TEXT, match_date TEXT, kickoff_label TEXT, "
        "home_name TEXT, away_name TEXT, home_score REAL, away_score REAL, status TEXT, "
        "total_shots REAL, total_shots_ontarget REAL, total_corners REAL, home_won_corners REAL, away_won_corners REAL, "
        "total_throws REAL, home_total_throws REAL, away_total_throws REAL, total_fouls REAL, total_cards REAL, referee_name TEXT, "
        "total_yellow_cards REAL, total_red_cards REAL)"
    )
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for match_id in (11, 12):  # 11 has a pre-kickoff forecast, 12 has none
        conn.execute(f"INSERT INTO matches VALUES ({match_id}, 78, '2026_27', ?, NULL, 'H', 'A', 2, 0, 'COMPLETED', "
                     "20, 7, 9, 5, 4, NULL, NULL, NULL, 18, 3, 'Ref', 3, 0)", (today,))
    conn.commit()
    conn.close()
    now = datetime.now(timezone.utc)
    log_path = tmp_path / "log.jsonl"
    rows = [
        {"match_id": 11, "kickoff_utc": (now - timedelta(hours=3)).isoformat(), "prediction_made_at_utc": (now - timedelta(days=1)).isoformat(),
         "home_name": "H", "away_name": "A", "probabilities": [0.6, 0.25, 0.15], "goal_markets": {}},
        {"match_id": 21, "kickoff_utc": (now + timedelta(hours=5)).isoformat(), "prediction_made_at_utc": now.isoformat(),
         "home_name": "X", "away_name": "Y", "probabilities": [0.4, 0.3, 0.3], "goal_markets": {"over_2.5": {"probability": 0.55}}},
    ]
    log_path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    state_path = tmp_path / "league.json"
    sent = []
    monkeypatch.setattr(telegram_notifier, "send_telegram_message", lambda msg, **kw: sent.append(msg) or True)
    common = ["--competition", "bundesliga", "--log-path", str(log_path), "--league-state-path", str(state_path)]

    for _ in range(2):
        assert telegram_notifier.main(["prematch", *common]) == 0
        assert telegram_notifier.main(["results", "--since-days", "3", "--db-path", str(db_path), *common]) == 0
    assert len(sent) == 2  # one pre-match message (match 21) and one result message (match 11), each once
    assert "Bundesliga Mac Oncesi Tahminleri (1 mac)" in sent[0] and "X vs Y" in sent[0] and "Tahmini Kadro" not in sent[0]
    assert "Bundesliga Mac Sonuclari (1 mac)" in sent[1] and "Tahmin: <b>1 (Dogru)</b>" in sent[1]
    state = telegram_notifier._load_league_state(state_path)
    assert state == {"prematch": {21}, "results": {11}}


def test_league_weekly_message_has_no_retrain_line(tmp_path):
    message = telegram_notifier.format_weekly_message(tmp_path / "missing.json", retrained=None, competition="serie_a")
    assert message.startswith("<b>Serie A Haftalik Ozet</b>") and "Durum" not in message


def test_league_weekly_summary_is_due_once_per_week_from_tuesday(tmp_path):
    path = tmp_path / "league.json"
    monday, tuesday = datetime(2026, 12, 7, 9, tzinfo=timezone.utc), datetime(2026, 12, 8, 9, tzinfo=timezone.utc)
    assert telegram_notifier._weekly_due("la_liga", path, monday) is None
    week = telegram_notifier._weekly_due("la_liga", path, tuesday)
    assert week == "2026-W50"
    telegram_notifier._save_league_state({"prematch": {1}, "results": set()}, path)
    telegram_notifier._mark_weekly_sent("la_liga", week, path)
    telegram_notifier._save_league_state({"prematch": {1, 2}, "results": set()}, path)  # keeps the weekly record
    assert telegram_notifier._weekly_due("la_liga", path, tuesday + timedelta(days=2)) is None
    assert telegram_notifier._weekly_due("serie_a", path, tuesday) == "2026-W50"
    assert telegram_notifier._load_league_state(path)["prematch"] == {1, 2}
