"""Bundesliga match page payload built from the stored DFL and ESPN files.

Lineups, the event timeline and per-player basics come from the ESPN match summary (``ESPN:summary``); formation,
head coach and player photos from the DFL lineup (``DFL:lineup``); team statistics combine the DFL measurements (xG,
corners, distance, sprints, passes, possession, tackles won) with ESPN's counts (shots, cards, saves, crosses). The
response has the same shape as the other competitions' match pages. Minutes played are derived from the substitution
events (90 minutes for a full match, stoppage time not counted); nothing else is estimated.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

SOURCE_LABEL = "DFL ve ESPN"
DFL_ROLES = {"GOALKEEPER": "G", "DEFENSE": "D", "MIDFIELD": "M", "ATTACK": "F"}  # the player's squad role (ESPN only says "SUB" on the bench)
GOAL_TYPES = {"goal", "goal---header", "goal---free-kick", "penalty---scored", "own-goal"}


def _num(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _position(abbr: Optional[str]) -> str:
    code = (abbr or "").upper()
    if code in {"G", "GK"}:
        return "G"
    if code.startswith(("CD", "LB", "RB", "D", "WB", "LWB", "RWB", "SW")):
        return "D"
    if code in {"F", "CF", "ST", "LW", "RW", "SS"} or code.startswith(("CF", "F")):
        return "F"
    return "M"


def _minute(clock: Optional[str]) -> Tuple[str, float]:
    """"90'+3'" -> ("90+3'", 90.03)."""
    numbers = [int(n) for n in re.findall(r"\d+", clock or "")]
    if not numbers:
        return "", 0.0
    base, extra = numbers[0], (numbers[1] if len(numbers) > 1 else 0)
    return (f"{base}+{extra}'" if extra else f"{base}'"), base + extra / 100.0


def _sides(espn: Dict[str, Any], match: Dict[str, Any]) -> Dict[str, int]:
    """ESPN team id -> local team id."""
    out: Dict[str, int] = {}
    for c in espn.get("competitors") or []:
        if c.get("team_id"):
            out[str(c["team_id"])] = match["home_id"] if c.get("homeAway") == "home" else match["away_id"]
    return out


def _dfl_people(lineup: Optional[Dict[str, Any]], side: str) -> Dict[str, Any]:
    team = (lineup or {}).get(side) or {}
    persons = ((team.get("startingEleven") or {}).get("persons") or []) + ((team.get("bench") or {}).get("persons") or [])
    return {
        "photos": {str(p.get("shirtNumber")): p.get("imageUrl") for p in persons if p.get("shirtNumber") is not None},
        "roles": {str(p.get("shirtNumber")): DFL_ROLES[p["role"]] for p in persons
                  if p.get("shirtNumber") is not None and p.get("role") in DFL_ROLES},
        "formation": (team.get("startingEleven") or {}).get("tacticalFormationName"),
        "coaches": [{"name": c.get("name"), "role": c.get("role"), "photo_url": c.get("imageUrl")}
                    for c in (team.get("coaches") or {}).get("persons") or []],
    }


def _minutes_played(events: List[Dict[str, Any]]) -> Dict[str, Tuple[Optional[float], Optional[float]]]:
    """ESPN player id -> (minute on, minute off) from the substitution events."""
    spans: Dict[str, Tuple[Optional[float], Optional[float]]] = {}
    for event in events:
        if event.get("type") != "substitution":
            continue
        people = event.get("participants") or []
        minute = _minute(event.get("clock"))[1]
        if len(people) >= 2:
            incoming, outgoing = str(people[0].get("id")), str(people[1].get("id"))
            spans[incoming] = (minute, spans.get(incoming, (None, None))[1])
            spans[outgoing] = (spans.get(outgoing, (None, None))[0], minute)
    return spans


def build_lineups(espn: Dict[str, Any], dfl_lineup: Optional[Dict[str, Any]], match: Dict[str, Any]) -> List[Dict[str, Any]]:
    people = {side: _dfl_people(dfl_lineup, side) for side in ("home", "away")}
    return lineups_from_espn(espn, match, people, bench_position=_position)


def lineups_from_espn(espn: Dict[str, Any], match: Dict[str, Any], people_by_side: Dict[str, Dict[str, Any]],
                      bench_position=_position) -> List[Dict[str, Any]]:
    """Lineups from the ESPN rosters; each league's feed adds photos, roles, captain, formation and coaches by shirt
    number (``people_by_side[side]``: ``photos``, ``roles``, ``captains``, ``formation``, ``coaches``)."""
    lineups = []
    for roster in espn.get("rosters") or []:
        side = roster.get("homeAway")
        if side not in ("home", "away"):
            continue
        people = people_by_side.get(side) or {}
        photos, roles, captains = people.get("photos") or {}, people.get("roles") or {}, people.get("captains") or set()
        countries = people.get("countries") or {}
        players = sorted(roster.get("players") or [], key=lambda p: int(p.get("formationPlace") or 99))

        def entry(p: Dict[str, Any]) -> Dict[str, Any]:
            jersey = str(p.get("jersey") or "")
            return {
                "id": int(p["id"]) if str(p.get("id") or "").isdigit() else None, "name": p.get("name") or "",
                "shirt": int(jersey) if jersey.isdigit() else None,
                "position": roles.get(jersey) or bench_position(p.get("position")), "captain": jersey in captains, "country": countries.get(jersey),
                "photo_url": photos.get(jersey), "rating": None, "is_match_rating": False,
            }

        is_home = side == "home"
        lineups.append({
            "team_id": match["home_id"] if is_home else match["away_id"],
            "team_name": match["home_name"] if is_home else match["away_name"],
            "score": match["home_score"] if is_home else match["away_score"],
            "formation": people.get("formation") or roster.get("formation") or "",
            "formation_matrix": [],
            "team_ratings": None,
            "starters": [entry(p) for p in players if p.get("starter")],
            "substitutes": [entry(p) for p in players if not p.get("starter")],
            "coaches": people.get("coaches") or [],
        })
    return lineups


def build_timeline(espn: Dict[str, Any], match: Dict[str, Any], lineups: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    teams = _sides(espn, match)
    names = {match["home_id"]: match["home_name"], match["away_id"]: match["away_name"]}
    photos = {p["id"]: p.get("photo_url") for lu in lineups for p in lu["starters"] + lu["substitutes"]}
    items: List[Tuple[float, int, Dict[str, Any]]] = []
    for event in espn.get("events") or []:
        kind = event.get("type") or ""
        label, key = _minute(event.get("clock"))
        team_id = teams.get(str(event.get("team_id")))
        people = event.get("participants") or []
        first = people[0] if people else {}
        first_id = int(first["id"]) if str(first.get("id") or "").isdigit() else None
        if kind in GOAL_TYPES or kind.startswith("goal") or event.get("scoring"):
            own = kind == "own-goal" or "own goal" in (event.get("description") or "").lower()
            penalty = "penalty" in kind
            credited = team_id
            if credited is None:
                continue
            assist = people[1] if len(people) > 1 and not own else {}
            items.append((key, 2, {
                "type": "goal", "goal_type": "Penalty" if penalty else ("Own goal" if own else "Goal"),
                "is_penalty": penalty, "is_own_goal": own, "minute": label,
                "team_id": credited, "team_name": names.get(credited, ""), "player_id": first_id,
                "player_name": first.get("name") or "", "photo_url": photos.get(first_id),
                "assist_id": int(assist["id"]) if str(assist.get("id") or "").isdigit() else None,
                "assist_name": assist.get("name"),
            }))
        elif kind in {"yellow-card", "red-card", "yellow-red-card"} or event.get("red") or event.get("yellow"):
            red = kind != "yellow-card"
            items.append((key, 2, {
                "type": "red_card" if red else "yellow_card", "minute": label, "team_id": team_id,
                "team_name": names.get(team_id, ""), "player_id": first_id, "player_name": first.get("name") or "",
                "photo_url": photos.get(first_id),
            }))
        elif kind == "substitution" and len(people) >= 2:
            incoming, outgoing = people[0], people[1]
            in_id = int(incoming["id"]) if str(incoming.get("id") or "").isdigit() else None
            out_id = int(outgoing["id"]) if str(outgoing.get("id") or "").isdigit() else None
            items.append((key, 3, {
                "type": "substitution", "minute": label, "team_id": team_id, "team_name": names.get(team_id, ""),
                "player_in_id": in_id, "player_in_name": incoming.get("name") or "", "player_in_photo": photos.get(in_id),
                "player_out_id": out_id, "player_out_name": outgoing.get("name") or "", "player_out_photo": photos.get(out_id),
            }))
    items.sort(key=lambda item: (item[0], item[1]))
    timeline = [item[2] for item in items]
    _credit_goals(timeline, match, names)
    return timeline


def _credit_goals(timeline: List[Dict[str, Any]], match: Dict[str, Any], names: Dict[int, str]) -> None:
    """Write the running score on every goal. ESPN's team on an own goal is not documented, so own goals are credited
    to the side that makes the running score end at the final result."""
    goals = [e for e in timeline if e["type"] == "goal"]
    final = (match.get("home_score"), match.get("away_score"))

    def run(flip_own: bool) -> Tuple[int, int]:
        home = away = 0
        for goal in goals:
            team = goal["team_id"]
            if goal["is_own_goal"] and flip_own:
                team = match["away_id"] if team == match["home_id"] else match["home_id"]
            goal["_credited"] = team
            home += team == match["home_id"]
            away += team == match["away_id"]
            goal["score"] = f"{home} - {away}"
        return home, away

    if any(g["is_own_goal"] for g in goals) and run(False) != tuple(int(x) for x in final if x is not None):
        run(True)
    else:
        run(False)
    for goal in goals:
        goal["team_id"] = goal.pop("_credited")
        goal["team_name"] = names.get(goal["team_id"], "")


def build_team_stats(dfl: Optional[Dict[str, Any]], espn: Dict[str, Any]) -> List[Dict[str, Any]]:
    stats = dfl or {}
    espn_sides = {t.get("homeAway"): t.get("statistics") or {} for t in espn.get("teams") or []}

    def from_dfl(key: str) -> Optional[Tuple[float, float]]:
        item = stats.get(key) or {}
        home, away = _num(item.get("homeValue")), _num(item.get("awayValue"))
        if home is None or away is None or (home == 0 and away == 0 and key in {"xGoals", "distanceCovered", "sprints"}):
            return None
        return home, away

    def from_espn(key: str) -> Optional[Tuple[float, float]]:
        home, away = _num((espn_sides.get("home") or {}).get(key)), _num((espn_sides.get("away") or {}).get(key))
        return (home, away) if home is not None and away is not None else None

    spec = [
        ("Şut & Hücum Hacmi", [
            ("Beklenen Gol (xG)", from_dfl("xGoals"), {"isXg": True}),
            ("Toplam Şut", from_espn("totalShots"), {}),
            ("İsabetli Şut", from_dfl("shotsOnTarget") or from_espn("shotsOnTarget"), {}),
            ("İsabetsiz Şut", from_dfl("shotsOffTarget"), {}),
            ("Bloklanan Şut", from_espn("blockedShots"), {}),
            ("Ofsayt", from_dfl("offsides") or from_espn("offsides"), {}),
        ]),
        ("Top Hakimiyeti & Pas", [
            ("Topa Sahip Olma", from_dfl("ballPossessionRatio") or from_espn("possessionPct"), {"suffix": "%"}),
            ("Toplam Pas", from_dfl("passes") or from_espn("totalPasses"), {}),
            ("İsabetli Pas", from_espn("accuratePasses"), {}),
            ("Pas İsabeti", from_dfl("passAccuracy"), {"suffix": "%"}),
            ("İsabetli Orta", from_espn("accurateCrosses"), {}),
            ("Toplam Orta", from_espn("totalCrosses"), {}),
            ("İsabetli Uzun Top", from_espn("accurateLongBalls"), {}),
        ]),
        ("Düello & Savunma", [
            ("Kazanılan İkili Mücadele", from_dfl("tacklesWon"), {}),
            ("Top Çalma (Tackle)", from_espn("totalTackles"), {}),
            ("Başarılı Tackle", from_espn("effectiveTackles"), {}),
            ("Pas Arası", from_espn("interceptions"), {}),
            ("Uzaklaştırma", from_espn("totalClearance"), {}),
        ]),
        ("Fiziksel", [
            ("Koşu Mesafesi (km)", from_dfl("distanceCovered"), {}),
            ("Sprint", from_dfl("sprints"), {}),
        ]),
        ("Kaleci", [
            ("Kurtarış", from_espn("saves"), {}),
        ]),
        ("Disiplin", [
            ("Faul", from_espn("foulsCommitted") or from_dfl("fouls"), {}),
            ("Korner", from_dfl("cornerKicks") or from_espn("wonCorners"), {}),
            ("Sarı Kart", from_espn("yellowCards"), {}),
            ("Kırmızı Kart", from_espn("redCards"), {}),
        ]),
    ]
    categories = []
    for title, rows in spec:
        items = []
        for label, pair, extra in rows:
            if pair is None:
                continue
            item = {"label": label, "home": pair[0], "away": pair[1], **extra}
            if extra.get("isXg"):
                item.update({"home": round(pair[0], 2), "away": round(pair[1], 2), "rawHome": pair[0], "rawAway": pair[1], "notFound": False})
            items.append(item)
        if items:
            categories.append({"category": title, "items": items})
    return categories


def build_player_stats(espn: Dict[str, Any], match: Dict[str, Any], lineups: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    spans = _minutes_played(espn.get("events") or [])
    by_id = {p["id"]: p for lu in lineups for p in lu["starters"] + lu["substitutes"]}
    out: Dict[str, List[Dict[str, Any]]] = {"home": [], "away": []}
    for roster in espn.get("rosters") or []:
        side = roster.get("homeAway")
        if side not in out:
            continue
        team_score = match["home_score"] if side == "home" else match["away_score"]
        opp_score = match["away_score"] if side == "home" else match["home_score"]
        for p in roster.get("players") or []:
            pid = int(p["id"]) if str(p.get("id") or "").isdigit() else None
            starter = bool(p.get("starter"))
            if not starter and not p.get("subbedIn"):
                continue
            on, off = spans.get(str(p.get("id")), (None, None))
            minutes = int(round((off if off is not None else 90) - ((on if on is not None else 0) if not starter else 0)))
            s = p.get("stats") or {}
            base = by_id.get(pid) or {}
            out[side].append({
                "id": pid, "name": p.get("name") or "", "shirt": base.get("shirt"), "position": base.get("position") or _position(p.get("position")),
                "is_starter": starter, "captain": bool(base.get("captain")), "photo_url": base.get("photo_url"),
                "minutes": max(minutes, 0),
                "goals": int(s.get("totalGoals") or 0), "assists": int(s.get("goalAssists") or 0),
                "shots": int(s.get("totalShots") or 0), "shots_ontarget": int(s.get("shotsOnTarget") or 0),
                "fouls_committed": int(s.get("foulsCommitted") or 0), "fouls_won": int(s.get("foulsSuffered") or 0),
                "offsides": int(s.get("offsides") or 0),
                "yellow_cards": int(s.get("yellowCards") or 0), "red_cards": int(s.get("redCards") or 0),
                "penalties_won": 0, "penalties_conceded": 0, "penalties_missed": 0,
                "saves": int(s.get("saves") or 0),
                "expected_goals": None, "expected_assists": None, "passes": None, "accurate_passes": None,
                "key_passes": None, "touches": None, "tackles": None, "interceptions": None, "clearances": None,
                "ball_recoveries": None, "duels_won": None, "duels_lost": None,
                "rating": None, "attack_rating": None, "defense_rating": None,
                "team_score": team_score or 0, "opp_score": opp_score or 0,
                "match_rating": None, "is_match_rating": False,
            })
    return out


def build_bundesliga_match_details(match: Dict[str, Any], dfl: Dict[str, Dict[str, Any]], espn: Dict[str, Dict[str, Any]],
                                   odds: List[Dict[str, Any]]) -> Dict[str, Any]:
    summary = espn.get("summary") or {}
    stats = dfl.get("stats")
    lineups = build_lineups(summary, dfl.get("lineup"), match) if summary else []
    xg = (stats or {}).get("xGoals") or {}
    home_xg, away_xg = _num(xg.get("homeValue")), _num(xg.get("awayValue"))
    has_xg = home_xg is not None and away_xg is not None and (home_xg > 0 or away_xg > 0)
    probability = (((stats or {}).get("winProbability") or {}).get("probability") or [None])[0]
    return {
        "metadata": {
            "match_id": match["match_id"], "kickoff_label": match["kickoff_label"], "ground": match["ground_name"] or summary.get("venue"),
            "referee": match["referee_name"], "attendance": summary.get("attendance"), "weather": None,
            "home_xg": home_xg if has_xg else None, "away_xg": away_xg if has_xg else None,
            "total_xg": round(home_xg + away_xg, 2) if has_xg else None,
            "xg_source": "DFL" if has_xg else None,
            "stats_source": SOURCE_LABEL if (stats or summary) else None,
            "dfl_win_probability": {
                "home": probability.get("homeTeamWinProbability"), "draw": probability.get("drawProbability"),
                "away": probability.get("guestTeamWinProbability"),
            } if isinstance(probability, dict) else None,
        },
        "lineups": lineups,
        "team_stats": build_team_stats(stats, summary) if (stats or summary) else [],
        "player_stats": build_player_stats(summary, match, lineups) if summary else {"home": [], "away": []},
        "events": [],
        "timeline": build_timeline(summary, match, lineups) if summary else [],
        "odds": odds,
    }
