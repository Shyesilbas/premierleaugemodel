"""Per-match ``player_stats`` and ``team_stats`` payloads for the Bundesliga, in the layout the UEFA cups store.

The squad, player profile, player compare and league statistics code reads one shape for every competition without
PulseLive data (see ``src/api/competition_squads.py``). For the Bundesliga that shape is derived from the stored ESPN
match summary (who played, goals, assists, shots, cards, fouls, saves; minutes from the substitution events) and the
DFL lineup (photos by shirt number, head coach) and match statistics (xG, possession, passes, corners, distance).
The result is stored under provider ``BUNDESLIGA`` so it never mixes with the raw ``DFL`` and ``ESPN`` payloads.

Player ids are the ESPN athlete ids; team ids are the local team ids, so the mapping from payload to local team is
the identity, as for UEFA. Nothing is estimated: fields neither feed carries per player stay ``None``.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from src.api.bundesliga_match_details import _dfl_people, _minutes_played, _num, _position

DERIVED_PROVIDER = "BUNDESLIGA"
DERIVED_KINDS = ("player_stats", "team_stats")
FULL_MATCH_MINUTES = 90


def _int(value: Any) -> int:
    number = _num(value)
    return int(number) if number is not None else 0


def _side_ids(match: Dict[str, Any]) -> Dict[str, int]:
    return {"home": int(match["home_id"]), "away": int(match["away_id"])}


def build_player_stats_payload(match: Dict[str, Any], espn: Optional[Dict[str, Any]], dfl_lineup: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Every player named in the matchday squads, ``played`` set for the starters and the substitutes who came on."""
    if not espn or not espn.get("rosters"):
        return None
    spans = _minutes_played(espn.get("events") or [])
    sides = _side_ids(match)
    data, coaches = [], {}
    for roster in espn.get("rosters") or []:
        side = roster.get("homeAway")
        if side not in sides:
            continue
        team_id = str(sides[side])
        people = _dfl_people(dfl_lineup, side)
        head = next((c for c in people["coaches"] if (c.get("role") or "").upper() == "HEADCOACH"), None) or (people["coaches"] or [None])[0]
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
            shirt = int(p["jersey"]) if str(p.get("jersey") or "").isdigit() else None
            data.append({
                "player_id": player_id, "player_name": p.get("name") or "", "team_id": team_id,
                "position": people["roles"].get(str(p.get("jersey"))) or _position(p.get("position")), "shirt": shirt, "age": None, "country": None,
                "photo_url": people["photos"].get(str(p.get("jersey"))), "captain": False,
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


def build_team_stats_payload(dfl_stats: Optional[Dict[str, Any]], espn: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Flat per-side numbers; DFL for what it measures (xG, possession, passes, corners, distance), ESPN for the rest."""
    dfl = dfl_stats or {}
    espn_sides = {t.get("homeAway"): t.get("statistics") or {} for t in (espn or {}).get("teams") or []}

    def dfl_value(key: str, side: str) -> Optional[float]:
        return _num((dfl.get(key) or {}).get(f"{side}Value"))

    def espn_value(key: str, side: str) -> Optional[float]:
        return _num((espn_sides.get(side) or {}).get(key))

    def first(*values: Optional[float]) -> Optional[float]:
        return next((v for v in values if v is not None), None)

    out: Dict[str, Dict[str, Any]] = {}
    for side in ("home", "away"):
        xg = dfl_value("xGoals", side)
        other = "away" if side == "home" else "home"
        has_xg = xg is not None and (xg > 0 or (dfl_value("xGoals", other) or 0) > 0)  # 0/0 before 2021/22
        distance = dfl_value("distanceCovered", side)
        out[side] = {
            "possession": first(dfl_value("ballPossessionRatio", side), espn_value("possessionPct", side)),
            "shots": first(espn_value("totalShots", side)),
            "shots_on_target": first(espn_value("shotsOnTarget", side), dfl_value("shotsOnTarget", side)),
            "shots_off_target": dfl_value("shotsOffTarget", side),
            "shots_blocked": espn_value("blockedShots", side),
            "expected_goals": round(xg, 2) if has_xg else None,
            "corners": first(dfl_value("cornerKicks", side), espn_value("wonCorners", side)),
            "offsides": first(dfl_value("offsides", side), espn_value("offsides", side)),
            "passes": first(dfl_value("passes", side), espn_value("totalPasses", side)),
            "passes_completed": espn_value("accuratePasses", side),
            "pass_accuracy": dfl_value("passAccuracy", side),
            "crosses": espn_value("totalCrosses", side),
            "crosses_completed": espn_value("accurateCrosses", side),
            "tackles": espn_value("totalTackles", side),
            "tackles_won": first(espn_value("effectiveTackles", side)),
            "duels_won": dfl_value("tacklesWon", side),
            "interceptions": espn_value("interceptions", side),
            "clearances": espn_value("totalClearance", side),
            "saves": espn_value("saves", side),
            "fouls": first(espn_value("foulsCommitted", side), dfl_value("fouls", side)),
            "yellow_cards": espn_value("yellowCards", side),
            "red_cards": espn_value("redCards", side),
            "distance_km": distance if distance else None,
            "sprints": dfl_value("sprints", side) or None,
        }
    if all(v is None for side in out.values() for v in side.values()):
        return None
    return out
