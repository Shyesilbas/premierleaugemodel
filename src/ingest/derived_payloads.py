"""Per-match ``player_stats`` and ``team_stats`` payloads in the layout the UEFA cups store, for leagues without PulseLive.

The squad, player profile, player compare and league statistics code reads one shape for every such competition (see
``src/api/competition_squads.py``). The ESPN match summary gives who played, goals, assists, shots, cards, fouls and
saves per player, and the substitution events give the minutes; each league adds what its own feed knows by shirt
number (photos, positions, captain, head coach) through a ``people`` dict per side::

    {"photos": {"7": url}, "roles": {"7": "F"}, "captains": {"7"}, "countries": {"7": "Italy"},
     "coaches": [{"name": ..., "role": ...}]}

Player ids are the ESPN athlete ids; team ids are the local team ids. Nothing is estimated: fields no feed carries per
player stay ``None``, and a substitute whose position no feed names gets ``None`` (the squad layer takes the most
frequent position across the season).
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from src.api.bundesliga_match_details import _minutes_played, _num, _position

FULL_MATCH_MINUTES = 90
DERIVED_KINDS = ("player_stats", "team_stats")


def _int(value: Any) -> int:
    number = _num(value)
    return int(number) if number is not None else 0


def empty_people() -> Dict[str, Any]:
    return {"photos": {}, "roles": {}, "captains": set(), "countries": {}, "coaches": []}


def _espn_position(raw: Optional[str]) -> Optional[str]:
    return None if (raw or "").upper() in {"", "SUB"} else _position(raw)


def player_stats_from_espn(match: Dict[str, Any], espn: Optional[Dict[str, Any]],
                           people_by_side: Optional[Dict[str, Dict[str, Any]]] = None) -> Optional[Dict[str, Any]]:
    """Every player named in the matchday squads, ``played`` set for the starters and the substitutes who came on."""
    if not espn or not espn.get("rosters"):
        return None
    spans = _minutes_played(espn.get("events") or [])
    sides = {"home": int(match["home_id"]), "away": int(match["away_id"])}
    data, coaches = [], {}
    for roster in espn.get("rosters") or []:
        side = roster.get("homeAway")
        if side not in sides:
            continue
        team_id = str(sides[side])
        people = (people_by_side or {}).get(side) or empty_people()
        staff = people.get("coaches") or []
        head = next((c for c in staff if (c.get("role") or "").upper() == "HEADCOACH"), None) or (staff or [None])[0]
        if head and head.get("name"):
            coaches[team_id] = head["name"]
        for p in roster.get("players") or []:
            player_id = str(p.get("id") or "")
            if not player_id:
                continue
            started = bool(p.get("starter"))
            played = started or bool(p.get("subbedIn"))
            on, off = spans.get(player_id, (None, None))
            if not played:
                minutes = 0
            elif started:
                minutes = int(round(off if off is not None else FULL_MATCH_MINUTES))
            else:
                minutes = int(round((off if off is not None else FULL_MATCH_MINUTES) - (on if on is not None else FULL_MATCH_MINUTES)))
            s = p.get("stats") or {}
            jersey = str(p.get("jersey") or "")
            data.append({
                "player_id": player_id, "player_name": p.get("name") or "", "team_id": team_id,
                "position": people["roles"].get(jersey) or _espn_position(p.get("position")),
                "shirt": int(jersey) if jersey.isdigit() else None, "age": None, "country": (people.get("countries") or {}).get(jersey),
                "photo_url": people["photos"].get(jersey), "captain": jersey in people.get("captains", set()),
                "started": started, "played": played, "minutes_played": max(minutes, 0), "rating": None,
                "shooting": {"goals": _int(s.get("totalGoals")), "total_shots": _int(s.get("totalShots")),
                             "shots_on_target": _int(s.get("shotsOnTarget")), "expected_goals": None},
                "passing": {"assists": _int(s.get("goalAssists")), "total_passes": None, "accurate_passes": None, "key_passes": None},
                "defending": {"tackles": None, "tackles_won": None, "clearances": None, "ball_recoveries": None, "interceptions": None},
                "general": {"yellow_cards": _int(s.get("yellowCards")), "red_cards": _int(s.get("redCards")),
                            "fouls": _int(s.get("foulsCommitted")), "was_fouled": _int(s.get("foulsSuffered")),
                            "offsides": _int(s.get("offsides")), "touches": None, "own_goals": _int(s.get("ownGoals"))},
                "goalkeeping": {"saves": _int(s.get("saves")), "goals_conceded": _int(s.get("goalsConceded"))},
                "physical": {"distance_km": None, "top_speed_kmh": None},
            })
    return {"data": data, "coaches": coaches} if data else None


# ---------------------------------------------------------------- La Liga


def laliga_people(page: Optional[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Photos, captain and head coach by shirt number from a LaLiga match page (2023/24 on). The page's ``position`` is
    an order number, not a role, so only the goalkeeper (order 1) is named."""
    out: Dict[str, Dict[str, Any]] = {}
    for side in ("home", "away"):
        team = ((page or {}).get("lineups") or {}).get(side) or {}
        people = empty_people()
        for entry in (team.get("starts") or []) + (team.get("subs") or []):
            shirt = entry.get("shirt_number")
            if shirt is None:
                continue
            key = str(shirt)
            photo = ((entry.get("photos") or {}).get("003") or {}).get("64x64")
            if photo:
                people["photos"][key] = photo
            if entry.get("captain"):
                people["captains"].add(key)
            if entry.get("status") == "start" and entry.get("position") == 1:
                people["roles"][key] = "G"
        manager = (team.get("manager") or [None])[0]
        if manager and (manager.get("person") or {}).get("name"):
            photo = ((manager.get("photos") or {}).get("003") or {}).get("64x64")
            people["coaches"] = [{"name": manager["person"]["name"], "role": "HEADCOACH", "photo_url": photo}]
        out[side] = people
    return out


# Opta key on the LaLiga match page -> flat team_stats field
OPTA_TEAM_STATS = {
    "possession": "possession_percentage", "shots": "total_scoring_att", "shots_on_target": "ontarget_scoring_att",
    "shots_off_target": "shot_off_target", "shots_blocked": "blocked_scoring_att", "corners": "won_corners",
    "offsides": "total_offside", "passes": "total_pass", "passes_completed": "accurate_pass", "crosses": "total_cross",
    "crosses_completed": "accurate_cross", "tackles": "total_tackle", "tackles_won": "won_tackle", "duels_won": "duel_won",
    "interceptions": "interception", "clearances": "total_clearance", "saves": "saves", "fouls": "fk_foul_lost",
    "yellow_cards": "total_yel_card", "red_cards": "total_red_card", "throw_ins": "total_throws",
}
# ESPN team statistic -> flat field, for matches without a LaLiga match page
ESPN_TEAM_STATS = {
    "possession": "possessionPct", "shots": "totalShots", "shots_on_target": "shotsOnTarget", "shots_blocked": "blockedShots",
    "corners": "wonCorners", "offsides": "offsides", "passes": "totalPasses", "passes_completed": "accuratePasses",
    "crosses": "totalCrosses", "crosses_completed": "accurateCrosses", "tackles": "totalTackles",
    "tackles_won": "effectiveTackles", "interceptions": "interceptions", "clearances": "totalClearance", "saves": "saves",
    "fouls": "foulsCommitted", "yellow_cards": "yellowCards", "red_cards": "redCards",
}


def opta_flat_team_stats(stats: Optional[Dict[str, Dict[str, Any]]], espn: Optional[Dict[str, Any]],
                         expected_goals: Optional[Dict[str, Optional[float]]] = None, missing_is_zero: bool = True) -> Optional[Dict[str, Any]]:
    """Flat per-side numbers from Opta-keyed team totals (``{"home": {opta key: value}, "away": ...}``), ESPN where
    there are none. Opta leaves a zero count out (``missing_is_zero``); Lega drops what it did not record, so there a
    missing key falls back to ESPN. ``expected_goals`` per side when the feed has xG."""
    stats = stats or {}
    has_opta = bool(stats.get("home") and stats.get("away"))
    espn_sides = {t.get("homeAway"): t.get("statistics") or {} for t in (espn or {}).get("teams") or []}
    out: Dict[str, Dict[str, Any]] = {}
    for side in ("home", "away"):
        row: Dict[str, Any] = {"expected_goals": (expected_goals or {}).get(side)}
        for field in OPTA_TEAM_STATS.keys() | ESPN_TEAM_STATS.keys():
            value = None
            if has_opta and field in OPTA_TEAM_STATS:
                value = _num(stats[side].get(OPTA_TEAM_STATS[field]))
                if value is None and missing_is_zero and field != "possession":
                    value = 0.0
            if value is None and field in ESPN_TEAM_STATS:
                value = _num((espn_sides.get(side) or {}).get(ESPN_TEAM_STATS[field]))
            row[field] = value
        if row.get("passes") and row.get("passes_completed") is not None:
            row["pass_accuracy"] = round(100.0 * row["passes_completed"] / row["passes"], 1)
        out[side] = row
    if all(v is None for side in out.values() for v in side.values()):
        return None
    return out


def team_stats_payload(page: Optional[Dict[str, Any]], espn: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """La Liga: Opta from the LaLiga match page, ESPN where there is no page. Neither feed has xG."""
    return opta_flat_team_stats((page or {}).get("stats"), espn)


# ---------------------------------------------------------------- Serie A

# Lega Serie A ``statsId`` -> the Opta key the other leagues use (match page categories, flat team stats, totals)
LEGA_OPTA_KEYS = {
    "corners": "won_corners", "throw-ins": "total_throws", "shots": "total_scoring_att", "shots-on-goal": "ontarget_scoring_att",
    "shotOffTarget": "shot_off_target", "blocked-shots": "blocked_scoring_att", "shots-at-goal-inside-box": "attempts_ibox",
    "shots-at-goal-outside-box": "attempts_obox", "bigChanceMissed": "big_chance_missed", "touchesInOppBox": "touches_in_opp_box",
    "key-passes": "total_att_assist", "possession-perc": "possession_percentage", "total-passes": "total_pass",
    "passes-completed": "accurate_pass", "totalFinalThirdPasses": "total_final_third_passes",
    "successfulFinalThirdPasses": "successful_final_third_passes", "crosses": "total_cross", "crosses-successful": "accurate_cross",
    "totalLongBalls": "total_long_balls", "tackles-total": "total_tackle", "tackles-successful": "won_tackle",
    "ballRecovery": "ball_recovery", "saves": "saves", "fouls": "fk_foul_lost", "fouls-suffered": "fk_foul_won",
    "yellow-cards": "total_yel_card", "red-cards": "total_red_card", "offsides": "total_offside",
}
# Counts no full match has at 0 for both sides: before 2023/24 Lega writes 0 for what it did not collect (passes,
# tackles, throw-ins), so a 0-0 there means "not recorded" and is dropped.
LEGA_ZERO_MEANS_MISSING = {"total_pass", "accurate_pass", "total_tackle", "won_tackle", "total_throws", "total_cross",
                           "total_scoring_att", "total_final_third_passes", "successful_final_third_passes", "total_long_balls",
                           "ball_recovery", "touches_in_opp_box", "attempts_ibox", "attempts_obox", "possession_percentage"}


def lega_opta_sides(page: Optional[Dict[str, Any]]) -> Optional[Dict[str, Dict[str, float]]]:
    """The stored Lega match payload's team statistics under Opta keys, or None when Lega has none for the match."""
    from src.ingest.providers.legaseriea import has_throw_ins

    stats = (page or {}).get("teamstats") or {}
    if not (stats.get("home") and stats.get("away")):
        return None
    season = (page or {}).get("season") or ""
    out: Dict[str, Dict[str, float]] = {"home": {}, "away": {}}
    for lega_key, opta_key in LEGA_OPTA_KEYS.items():
        home, away = _num(stats["home"].get(lega_key)), _num(stats["away"].get(lega_key))
        if home is None or away is None:
            continue
        if opta_key in LEGA_ZERO_MEANS_MISSING and home == 0 and away == 0:
            continue
        if opta_key == "total_throws" and not has_throw_ins(season):
            continue
        out["home"][opta_key], out["away"][opta_key] = home, away
    return out if out["home"] else None


def lega_expected_goals(page: Optional[Dict[str, Any]]) -> Optional[Dict[str, float]]:
    """Lega's xG per side (from 2024/25; the key exists as 0 before)."""
    from src.ingest.providers.legaseriea import has_xg

    stats = (page or {}).get("teamstats") or {}
    if not has_xg((page or {}).get("season") or "") or not (stats.get("home") and stats.get("away")):
        return None
    home, away = _num(stats["home"].get("expected-goals")), _num(stats["away"].get("expected-goals"))
    if home is None or away is None or (home == 0 and away == 0):
        return None
    return {"home": home, "away": away}


def lega_people(page: Optional[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Role, captain, nationality and head coach by shirt number from the Lega lineups (no photos: Lega's are 600 KB
    portraits with no small size)."""
    out: Dict[str, Dict[str, Any]] = {}
    lineups = (page or {}).get("lineups") or {}
    for side in ("home", "away"):
        team = lineups.get(side) or {}
        people = empty_people()
        for p in team.get("players") or []:
            shirt = str(p.get("shirt") or "")
            if not shirt:
                continue
            if p.get("position"):
                people["roles"][shirt] = p["position"]
            if p.get("captain"):
                people["captains"].add(shirt)
            if p.get("nationality"):
                people["countries"][shirt] = p["nationality"]
        if team.get("coach"):
            people["coaches"] = [{"name": team["coach"], "role": "HEADCOACH", "photo_url": None}]
        people["formation"] = team.get("formation") or None
        out[side] = people
    return out


def seriea_team_stats_payload(page: Optional[Dict[str, Any]], espn: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    return opta_flat_team_stats(lega_opta_sides(page), espn, lega_expected_goals(page), missing_is_zero=False)
