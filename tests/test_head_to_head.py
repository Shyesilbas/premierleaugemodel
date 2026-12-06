"""Head-to-head endpoint: last five finished meetings before the match, either venue, same competition."""

import sqlite3

import pytest
from fastapi import HTTPException

from src.api.routes import fixtures


def _db(rows):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE matches (match_id INTEGER, competition_id INTEGER, season TEXT, gameweek INTEGER, stage TEXT, "
        "match_date TEXT, kickoff_label TEXT, home_id INTEGER, home_name TEXT, away_id INTEGER, away_name TEXT, "
        "home_score REAL, away_score REAL)"
    )
    conn.executemany("INSERT INTO matches VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    return conn


def _row(mid, label, home, away, hs=None, as_=None, comp=39):
    names = {1: "Chelsea", 2: "Liverpool", 3: "Arsenal"}
    return (mid, comp, "2025_26", 1, "league", "", label, home, names[home], away, names[away], hs, as_)


def _call(monkeypatch, rows, match_id):
    monkeypatch.setattr(fixtures, "get_db", lambda: _db(rows))
    return fixtures.get_match_head_to_head(match_id)


def test_last_five_meetings_before_the_match_newest_first(monkeypatch):
    rows = [_row(100, "Sat 5 Dec 2026, 12:30 GMT", 1, 2)]
    # Seven earlier meetings across both venues, one later meeting, one other opponent, one other competition.
    for i in range(7):
        home, away = (1, 2) if i % 2 else (2, 1)
        rows.append(_row(10 + i, f"Sat {i + 1} Mar 2025, 15:00 GMT", home, away, 2, 1))
    rows.append(_row(200, "Sat 1 May 2027, 15:00 BST", 1, 2, 0, 0))
    rows.append(_row(300, "Sat 1 Feb 2025, 15:00 GMT", 1, 3, 5, 0))
    rows.append(_row(400, "Wed 1 Oct 2025, 20:00 BST", 1, 2, 9, 9, comp=2))
    out = _call(monkeypatch, rows, 100)
    assert [m["match_id"] for m in out["meetings"]] == [16, 15, 14, 13, 12]
    # Home side wins every meeting: Chelsea (this match's home team) won 15 and 13, Liverpool 16, 14 and 12.
    assert out["summary"] == {"home_wins": 2, "away_wins": 3, "draws": 0, "home_goals": 7, "away_goals": 8}


def test_fewer_than_five_and_none(monkeypatch):
    rows = [_row(100, "Sat 5 Dec 2026, 12:30 GMT", 1, 2), _row(11, "Sat 1 Mar 2025, 15:00 GMT", 2, 1, 1, 1)]
    out = _call(monkeypatch, rows, 100)
    assert len(out["meetings"]) == 1 and out["summary"]["draws"] == 1
    assert _call(monkeypatch, rows[:1], 100)["meetings"] == []


def test_unknown_match_is_404(monkeypatch):
    with pytest.raises(HTTPException) as err:
        _call(monkeypatch, [], 999)
    assert err.value.status_code == 404
