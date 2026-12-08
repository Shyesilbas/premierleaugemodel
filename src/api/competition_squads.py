"""Squad, player season totals and managers for clubs of a competition without PulseLive data.

UEFA cups read the per-match payloads stored by ``sync_uefa_match_stats`` (provider ``UEFA``), the Bundesliga the
ones ``sync_bundesliga_match_data`` derives from DFL and ESPN (provider ``BUNDESLIGA``) and La Liga the ones
``sync_laliga_match_data`` derives from LaLiga and ESPN (provider ``LALIGA``) and Serie A the ones
``sync_seriea_match_data`` derives from Lega Serie A and ESPN (provider ``LEGASERIEA``) and Ligue 1 the ones
``sync_ligue1_match_data`` derives from LFP and ESPN (provider ``LFP``), all in one layout: the squad of a
club is everyone named in its matchday squads that season, with the shirt, photo and age of the latest one and the
position it was named in most often, and the manager is the coach of its latest lineup. In both the payload team ids are the local team ids. A national league keeps reading the TheStatsAPI
files stored earlier (squads and managers as competition payloads, team ids matched by club name). UEFA publishes no
market values or player ratings, so those stay empty for the cups.
"""

from __future__ import annotations

import os
import sqlite3
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

from src.analytics.player_ratings import score_external_player_entry
from src.db.database import decode_payload
from src.ingest.club_names import club_similarity

UEFA_PROVIDER = "UEFA"
BUNDESLIGA_PROVIDER = "BUNDESLIGA"
LALIGA_PROVIDER = "LALIGA"
LEGASERIEA_PROVIDER = "LEGASERIEA"
LFP_PROVIDER = "LFP"
LEGACY_PROVIDER = "TheStatsAPI"
PER_MATCH_PROVIDERS = {"uefa": UEFA_PROVIDER, "bundesliga": BUNDESLIGA_PROVIDER, "laliga": LALIGA_PROVIDER,
                       "legaseriea": LEGASERIEA_PROVIDER, "lfp": LFP_PROVIDER}  # competition provider -> payload provider
MATCH_THRESHOLD = 0.95


def _is_uefa(comp_id: int) -> bool:
    from src.competitions.registry import get_competition
    return get_competition(comp_id).provider == "uefa"


def _per_match_squads(comp_id: int) -> bool:
    """Squads, managers and team ids come from the per-match player payloads (UEFA cups, Bundesliga)."""
    from src.competitions.registry import get_competition
    return get_competition(comp_id).provider in PER_MATCH_PROVIDERS


def provider_for(comp_id: int) -> str:
    """Provider name of the stored per-match payloads of a competition."""
    from src.competitions.registry import get_competition
    return PER_MATCH_PROVIDERS.get(get_competition(comp_id).provider, LEGACY_PROVIDER)


def _db_version(conn: sqlite3.Connection) -> Optional[Tuple[int, int]]:
    """mtime of the database file and its WAL, so a sync that writes new payloads drops the cached season; None for in-memory."""
    path = next((r["file"] for r in conn.execute("PRAGMA database_list") if r["name"] == "main"), "")
    if not path:
        return None
    stamps = [os.stat(f).st_mtime_ns if os.path.exists(f) else 0 for f in (path, path + "-wal")]
    return stamps[0], stamps[1]


def _cached(conn: sqlite3.Connection, key: Tuple[Any, ...], build):
    """Season data built once per database version, like the PL's season player cache (state._season_players_cache)."""
    from src.api import state
    version = _db_version(conn)
    if version is None:
        return build()
    full_key = (*key, version)
    if full_key not in state._competition_squads_cache:
        for stale in [k for k in state._competition_squads_cache if k[:-1] == key]:
            state._competition_squads_cache.pop(stale, None)
        state._competition_squads_cache[full_key] = build()
    return state._competition_squads_cache[full_key]


def _uefa_player_payloads(conn: sqlite3.Connection, comp_id: int, season: str) -> List[Tuple[sqlite3.Row, Dict[str, Any]]]:
    """Every match of the season with its decoded player_stats payload, decoded once per database version.

    Callers only read the rows and payloads; never mutate them.
    """
    def build():
        rows = conn.execute(
            "SELECT m.*, p.payload FROM external_match_payloads p "
            "JOIN matches m ON m.match_id = p.match_id WHERE m.competition_id = ? AND m.season = ? AND p.provider = ? "
            "AND p.kind = 'player_stats' ORDER BY m.match_date, m.match_id",
            (comp_id, season, provider_for(comp_id)),
        ).fetchall()
        return [(r, decode_payload(r["payload"]) or {}) for r in rows]
    return _cached(conn, ("player_stats", comp_id, season), build)


def _club_market_values(conn: sqlite3.Connection, comp_id: int, season: str) -> Dict[str, List[sqlite3.Row]]:
    """Transfermarkt rows of the season per local team id (``fetch_transfermarkt_league``); empty when never fetched."""
    try:
        rows = conn.execute(
            "SELECT * FROM player_market_values WHERE competition_id = ? AND season = ?", (comp_id, season),
        ).fetchall()
    except sqlite3.OperationalError:  # a database without the market value tables
        return {}
    out: Dict[str, List[sqlite3.Row]] = {}
    for row in rows:
        out.setdefault(str(row["team_id"]), []).append(row)
    return out


def _with_market_values(squads: List[Dict[str, Any]], values: Dict[str, List[sqlite3.Row]]) -> List[Dict[str, Any]]:
    """Market value, age, nationality, Transfermarkt id and (when the feed has none) photo from the club's Transfermarkt squad, the player matched by name.

    Once a competition has Transfermarkt rows, every player carries ``tm_id`` (``None`` when unmatched), so the market
    value history is never looked up with a feed id that happens to be numeric too."""
    from src.api.european_fixtures import same_person
    for squad in squads:
        candidates = values.get(str(squad["team"]["id"])) or []
        for player in squad["data"] if values else ():
            player["tm_id"] = None
            match = next((c for c in candidates if same_person(player.get("name") or "", c["name"] or "")), None)
            if match is None:
                continue
            player["tm_id"] = str(match["player_id"])
            player["market_value"] = match["market_value"]
            player["age"] = player.get("age") or match["age"]
            player["nationality"] = player.get("nationality") or match["nationality"]
            # the feed's photo wins; Lega Serie A has none small enough, so its players show the Transfermarkt portrait
            if not player.get("photo_url") and "photo_url" in match.keys():
                player["photo_url"] = match["photo_url"]
    return squads


def _uefa_squads(conn: sqlite3.Connection, comp_id: int, season: str) -> List[Dict[str, Any]]:
    """One squad payload per club, in the stored squad layout, from everyone named in its matchday squads."""
    names: Dict[str, str] = {}
    players: Dict[str, Dict[str, Dict[str, Any]]] = {}
    positions: Dict[Tuple[str, str], Counter] = {}
    for row, payload in _uefa_player_payloads(conn, comp_id, season):
        names[str(row["home_id"])], names[str(row["away_id"])] = row["home_name"], row["away_name"]
        for e in payload.get("data") or []:
            team_id = str(e.get("team_id") or "")
            if not team_id or not e.get("player_id"):
                continue
            seen = positions.setdefault((team_id, e["player_id"]), Counter())
            if e.get("position"):
                seen[e["position"]] += 1
            previous = players.get(team_id, {}).get(e["player_id"]) or {}
            players.setdefault(team_id, {})[e["player_id"]] = {  # later matches overwrite: the latest shirt, age and photo win
                "id": e["player_id"], "name": e.get("player_name"),
                "position": seen.most_common(1)[0][0] if seen else "M",  # the most frequent named one (bench entries name none)
                "age": e.get("age") or previous.get("age"), "nationality": e.get("country") or previous.get("nationality"),
                "market_value": None, "current_team": {"jersey_number": e.get("shirt")},
                "photo_url": e.get("photo_url") or previous.get("photo_url"),
            }
    squads = [{"team": {"id": tid, "name": names.get(tid, "")}, "data": list(squad.values())} for tid, squad in players.items()]
    return _with_market_values(squads, _club_market_values(conn, comp_id, season))


def _uefa_managers(conn: sqlite3.Connection, comp_id: int, season: str) -> Dict[str, Any]:
    names: Dict[str, str] = {}
    managers: Dict[str, Dict[str, str]] = {}
    for row, payload in _uefa_player_payloads(conn, comp_id, season):
        names[str(row["home_id"])], names[str(row["away_id"])] = row["home_name"], row["away_name"]
        for team_id, coach in (payload.get("coaches") or {}).items():
            managers[team_id] = {"name": coach, "team": names.get(team_id, "")}
    return {"managers": managers}


def _competition_payloads(conn: sqlite3.Connection, comp_id: int, season: str, kind: str) -> List[Dict[str, Any]]:
    if _per_match_squads(comp_id):
        if kind == "squad":
            return _cached(conn, ("squad", comp_id, season), lambda: _uefa_squads(conn, comp_id, season))
        if kind == "managers":
            managers = _cached(conn, ("managers", comp_id, season), lambda: _uefa_managers(conn, comp_id, season))
            return [managers] if managers["managers"] else []
        return []
    rows = conn.execute(
        "SELECT payload FROM external_competition_payloads WHERE competition_id = ? AND season = ? AND provider = ? AND kind = ?",
        (comp_id, season, LEGACY_PROVIDER, kind),
    ).fetchall()
    return [decode_payload(r["payload"]) for r in rows]


def find_club_payload(conn: sqlite3.Connection, comp_id: int, season: str, kind: str, club_name: str) -> Optional[Dict[str, Any]]:
    best, best_score = None, 0.0
    for payload in _competition_payloads(conn, comp_id, season, kind):
        score = club_similarity(payload.get("team", {}).get("name", ""), club_name)
        if score > best_score:
            best, best_score = payload, score
    return best if best_score >= MATCH_THRESHOLD else None


def _uefa_photo_fallback(comp_id: int, season: str, player_id: Any) -> Optional[str]:
    """Synthesize a UEFA CDN portrait URL when a numeric UEFA player id is present."""
    pid = str(player_id or "").strip()
    if not pid.isdigit() or not _is_uefa(comp_id):
        return None
    comp_code = 1 if comp_id == 2 else 14
    parts = str(season or "").split("_")
    year = f"20{parts[1]}" if len(parts) == 2 and parts[1].isdigit() else "2027"
    return f"https://img.uefa.com/imgml/TP/players/{comp_code}/{year}/324x324/{pid}.jpg"


def _newest_photo(current: Optional[str], candidate: Optional[str]) -> Optional[str]:
    """Prefer the photo URL carrying the newest season year (e.g. /2027/ over /2023/)."""
    if not candidate:
        return current
    if not current:
        return candidate
    import re
    m_cur = re.search(r"/(\d{4})/", str(current))
    m_can = re.search(r"/(\d{4})/", str(candidate))
    if m_cur and m_can:
        return candidate if int(m_can.group(1)) >= int(m_cur.group(1)) else current
    return candidate


def _season_totals(conn: sqlite3.Connection, comp_id: int, season: str, provider_team_id: str) -> Dict[str, Dict[str, Any]]:
    teams = _local_team_ids(conn, comp_id, season)
    local_team_id, _ = teams.get(provider_team_id, (None, None))
    totals: Dict[str, Dict[str, Any]] = {}
    for row, payload in _uefa_player_payloads(conn, comp_id, season):
        is_home = local_team_id is not None and row["home_id"] == local_team_id
        team_score = row["home_score"] if is_home else row["away_score"]
        opp_score = row["away_score"] if is_home else row["home_score"]
        for entry in payload.get("data") or []:
            if entry.get("team_id") != provider_team_id or not entry.get("played"):
                continue
            t = totals.setdefault(entry["player_id"], {"appearances": 0, "starts": 0, "minutes": 0, "goals": 0, "assists": 0, "yellow": 0, "red": 0, "ratings": []})
            t["appearances"] += 1
            t["starts"] += 1 if entry.get("started") else 0
            t["minutes"] += entry.get("minutes_played") or 0
            t["goals"] += (entry.get("shooting") or {}).get("goals") or 0
            t["assists"] += (entry.get("passing") or {}).get("assists") or 0
            t["yellow"] += (entry.get("general") or {}).get("yellow_cards") or 0
            t["red"] += (entry.get("general") or {}).get("red_cards") or 0
            scored = score_external_player_entry(entry, team_score, opp_score, entry.get("position"))
            if scored is not None:
                t["ratings"].append(scored["overall"])
    return totals


def _money(eur: float) -> str:
    return f"€{eur / 1e9:.2f}B" if eur >= 1e9 else f"€{eur / 1e6:.1f}M"


def _is_past_season(comp_id: int, season: str) -> bool:
    """A stored TheStatsAPI squad is today's registered players, so it only describes the current season (UEFA squads are per season)."""
    from src.competitions.registry import get_competition
    return season != get_competition(comp_id).default_season


def build_squad_profile(conn: sqlite3.Connection, comp_id: int, season: str, team_id: int, team_name: str) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """Return (squad, team market value, provider season stats); empty when nothing was synced.

    For a past season only players who actually played that season are listed, with their current market
    value, and no team total is given (the roster the provider returns is today's, not that season's)."""
    squad_payload = find_club_payload(conn, comp_id, season, "squad", team_name)
    stats_payload = find_club_payload(conn, comp_id, season, "team_stats", team_name)
    if not squad_payload:
        return [], None, stats_payload

    provider_team_id = squad_payload["team"]["id"]
    totals = _season_totals(conn, comp_id, season, provider_team_id)
    squad, values = [], []
    for p in squad_payload.get("data") or []:
        value = p.get("market_value")
        if value:
            values.append(float(value))
        t = totals.get(p["id"], {})
        ratings = t.get("ratings") or []
        squad.append({
            "id": p["id"],
            "tm_id": p.get("tm_id", p["id"]),
            "name": p.get("name"),
            "position": p.get("position") or "M",
            "shirt": (p.get("current_team") or {}).get("jersey_number"),
            "country": p.get("nationality"),
            "age": p.get("age"),
            "contract_until": p.get("contract_until"),
            "market_value_eur": round(float(value) / 1e6, 1) if value else None,
            "market_value_formatted": _money(float(value)) if value else None,
            "appearances": t.get("appearances", 0),
            "starts": t.get("starts", 0),
            "minutes": t.get("minutes", 0),
            "goals": t.get("goals", 0),
            "assists": t.get("assists", 0),
            "yellow_cards": t.get("yellow", 0),
            "red_cards": t.get("red", 0),
            "avg_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
            "captain": False,
            "photo_url": p.get("photo_url") or _uefa_photo_fallback(comp_id, season, p.get("id")),
        })
    past = _is_past_season(comp_id, season)
    if past:
        known = {p["id"] for p in squad}
        for player_id, info in stats_roster(conn, comp_id, season).items():
            if info["provider_team_id"] != provider_team_id or player_id in known:
                continue
            t = totals.get(player_id, {})
            ratings = t.get("ratings") or []
            squad.append({
                "id": player_id, "tm_id": player_id, "name": info["name"], "position": info["position"] or "M", "shirt": None,
                "country": None, "age": None, "contract_until": None, "market_value_eur": None, "market_value_formatted": None,
                "appearances": t.get("appearances", 0), "starts": t.get("starts", 0), "minutes": t.get("minutes", 0),
                "goals": t.get("goals", 0), "assists": t.get("assists", 0), "yellow_cards": t.get("yellow", 0), "red_cards": t.get("red", 0),
                "avg_rating": round(sum(ratings) / len(ratings), 2) if ratings else None, "captain": False,
                "photo_url": _uefa_photo_fallback(comp_id, season, player_id),
            })
        squad = [p for p in squad if p["appearances"] > 0]
    squad.sort(key=lambda p: -(p["market_value_eur"] or 0))

    market_value = None
    if values and not past:
        total, average = sum(values), sum(values) / len(values)
        market_value = {
            "team_id": team_id, "name": team_name, "season": season,
            "market_value_eur": total, "avg_market_value_eur": average, "squad_size": len(values),
            "formatted": _money(total), "avg_formatted": _money(average),
            "history": [{"season": season, "season_label": season.replace("_", "/"), "market_value_eur": total,
                         "avg_market_value_eur": average, "squad_size": len(values),
                         "formatted": _money(total), "avg_formatted": _money(average)}],
        }
    return squad, market_value, stats_payload


def _local_team_ids(conn: sqlite3.Connection, comp_id: int, season: str) -> Dict[str, Tuple[int, str]]:
    """Map provider team ids to the local team id and name: identity for per-match payloads, by club name for TheStatsAPI files."""
    local: Dict[int, str] = {}
    for row in conn.execute("SELECT home_id, home_name, away_id, away_name FROM matches WHERE competition_id = ? AND season = ?", (comp_id, season)):
        local[row["home_id"]], local[row["away_id"]] = row["home_name"], row["away_name"]
    if _per_match_squads(comp_id):
        return {str(team_id): (team_id, name) for team_id, name in local.items()}
    mapping: Dict[str, Tuple[int, str]] = {}
    for payload in _competition_payloads(conn, comp_id, season, "squad"):
        name = payload["team"]["name"]
        best = max(local.items(), key=lambda item: club_similarity(name, item[1]), default=None)
        if best and club_similarity(name, best[1]) >= MATCH_THRESHOLD:
            mapping[payload["team"]["id"]] = best
    return mapping


def _market_value(raw: Any) -> Optional[Dict[str, Any]]:
    if not raw:
        return None
    millions = round(float(raw) / 1e6, 1)
    return {"market_value_eur": millions, "formatted": _money(float(raw))}


def stats_roster(conn: sqlite3.Connection, comp_id: int, season: str) -> Dict[str, Dict[str, Any]]:
    """Everyone who played in the season, from the match player stats (covers players who have since left)."""
    roster: Dict[str, Dict[str, Any]] = {}
    for _, payload in _uefa_player_payloads(conn, comp_id, season):
        for e in payload.get("data") or []:
            if e.get("played") and e.get("player_id"):
                roster.setdefault(e["player_id"], {"name": e.get("player_name"), "position": e.get("position"), "provider_team_id": e.get("team_id")})
    return roster


def _appeared_player_ids(conn: sqlite3.Connection, comp_id: int, season: str) -> set:
    return {e["player_id"] for _, payload in _uefa_player_payloads(conn, comp_id, season)
            for e in payload.get("data") or [] if e.get("played")}


def list_squad_players(conn: sqlite3.Connection, comp_id: int, season: str, team_id: Optional[int], search: Optional[str], limit: int) -> Dict[str, Any]:
    teams = _local_team_ids(conn, comp_id, season)
    needle = (search or "").lower()
    appeared = _appeared_player_ids(conn, comp_id, season) if _is_past_season(comp_id, season) else None
    players = []
    for payload in _competition_payloads(conn, comp_id, season, "squad"):
        local_id, local_name = teams.get(payload["team"]["id"], (None, payload["team"]["name"]))
        if team_id is not None and local_id != team_id:
            continue
        for p in payload.get("data") or []:
            if appeared is not None and p["id"] not in appeared:
                continue
            if needle and needle not in (p.get("name") or "").lower() and needle not in local_name.lower():
                continue
            value = _market_value(p.get("market_value"))
            players.append({
                "id": p["id"], "teamId": local_id, "teamName": local_name, "name": p.get("name"),
                "position": p.get("position"), "age": p.get("age"), "nationality": p.get("nationality"),
                "market_value": p.get("market_value"), "market_value_eur": value["market_value_eur"] if value else None,
                "photo_url": p.get("photo_url"),
            })
    if appeared is not None:
        listed = {p["id"] for p in players}
        for player_id, info in stats_roster(conn, comp_id, season).items():
            if player_id in listed or (team_id is not None and teams.get(info["provider_team_id"], (None,))[0] != team_id):
                continue
            local_id, local_name = teams.get(info["provider_team_id"], (None, ""))
            if needle and needle not in (info["name"] or "").lower() and needle not in local_name.lower():
                continue
            players.append({"id": player_id, "teamId": local_id, "teamName": local_name, "name": info["name"], "position": info["position"],
                            "age": None, "nationality": None, "market_value": None, "market_value_eur": None})
    players.sort(key=lambda p: -(p["market_value"] or 0))
    return {"players": players[:limit], "total": len(players)}


def career_totals(conn: sqlite3.Connection, comp_id: int, player_id: str) -> Dict[str, int]:
    """Matches, goals and assists over every stored season of the competition (the PL profile's ``total_*`` fields);
    every player's totals are counted once per database version."""
    def build():
        totals: Dict[str, Dict[str, int]] = {}
        seasons = [r["season"] for r in conn.execute("SELECT DISTINCT season FROM matches WHERE competition_id = ?", (comp_id,))]
        for season in seasons:
            for _, payload in _uefa_player_payloads(conn, comp_id, season):
                for e in payload.get("data") or []:
                    if not e.get("played") or not e.get("player_id"):
                        continue
                    t = totals.setdefault(e["player_id"], {"total_appearances": 0, "total_goals": 0, "total_assists": 0})
                    t["total_appearances"] += 1
                    t["total_goals"] += (e.get("shooting") or {}).get("goals") or 0
                    t["total_assists"] += (e.get("passing") or {}).get("assists") or 0
        return totals
    found = _cached(conn, ("career", comp_id), build).get(player_id)
    return dict(found) if found else {"total_appearances": 0, "total_goals": 0, "total_assists": 0}


def build_player_profile(conn: sqlite3.Connection, comp_id: int, season: str, player_id: str) -> Optional[Dict[str, Any]]:
    teams = _local_team_ids(conn, comp_id, season)
    found, provider_team_id = None, None
    for payload in _competition_payloads(conn, comp_id, season, "squad"):
        found = next((p for p in payload.get("data") or [] if p["id"] == player_id), None)
        if found:
            provider_team_id = payload["team"]["id"]
            break
    if not found:
        info = stats_roster(conn, comp_id, season).get(player_id)
        if info is None:
            return None
        provider_team_id = info["provider_team_id"]
        found = {"id": player_id, "name": info["name"], "position": info["position"], "current_team": {}}

    local_id, local_name = teams.get(provider_team_id, (None, found.get("current_team", {}).get("name", "")))
    matches, ratings = [], []
    for row, payload in _uefa_player_payloads(conn, comp_id, season):
        entry = next((e for e in payload.get("data") or [] if e["player_id"] == player_id), None)
        if not entry or not entry.get("played"):
            continue
        is_home = row["home_id"] == local_id
        shooting, passing = entry.get("shooting") or {}, entry.get("passing") or {}
        team_score = row["home_score"] if is_home else row["away_score"]
        opp_score = row["away_score"] if is_home else row["home_score"]
        scored = score_external_player_entry(entry, team_score, opp_score, entry.get("position") or found.get("position"))
        rating_val = scored["overall"] if scored is not None else None
        if rating_val is not None:
            ratings.append(rating_val)
        matches.append({
            "match_id": row["match_id"], "gameweek": row["gameweek"], "season": row["season"], "kickoff": row["kickoff_label"],
            "is_home": is_home, "team_id": local_id, "team_name": local_name,
            "opponent_id": row["away_id"] if is_home else row["home_id"],
            "opponent_name": row["away_name"] if is_home else row["home_name"],
            "team_score": int(team_score) if team_score is not None else None,
            "opp_score": int(opp_score) if opp_score is not None else None,
            "started": bool(entry.get("started")), "minutes_played": entry.get("minutes_played") or 0,
            "goals": shooting.get("goals") or 0, "assists": passing.get("assists") or 0,
            "expected_goals": shooting.get("expected_goals"), "expected_assists": shooting.get("expected_assists"),
            "rating": rating_val,
        })
    return {
        "player": {
            "id": found["id"], "name": found.get("name"), "position": found.get("position"),
            "teamId": local_id, "teamName": local_name, "age": found.get("age"),
            "country": found.get("nationality"), "nationality": found.get("nationality"),
            "shirt": (found.get("current_team") or {}).get("jersey_number"),
            "contract_until": found.get("contract_until"), "preferred_foot": found.get("preferred_foot"),
            "height_cm": found.get("height_cm"),
            "photo_url": found.get("photo_url"),
            "market_value": {**_market_value(found.get("market_value")), "tm_id": found.get("tm_id")}
            if found.get("market_value") else None,
            "tm_id": found.get("tm_id"),
            **career_totals(conn, comp_id, player_id),
        },
        "season": season,
        "season_stats": {
            "appearances": len(matches), "minutes": sum(m["minutes_played"] for m in matches),
            "goals": sum(m["goals"] for m in matches), "assists": sum(m["assists"] for m in matches),
            "average_rating": round(sum(ratings) / len(ratings), 1) if ratings else None,
            "rated_matches_count": len(ratings),
        },
        "matches": matches,
    }


def club_managers(conn: sqlite3.Connection, comp_id: int, season: str) -> Dict[int, str]:
    """Local team id -> current manager, from the fixture list the provider returned at sync time."""
    stored = _competition_payloads(conn, comp_id, season, "managers")
    if not stored:
        return {}
    teams = _local_team_ids(conn, comp_id, season)
    managers: Dict[int, str] = {}
    for provider_team_id, entry in (stored[0].get("managers") or {}).items():
        local = teams.get(provider_team_id)
        if local is None:  # the squad sync maps ids by name; fall back to the club name stored with the manager
            candidates = conn.execute("SELECT DISTINCT home_id AS id, home_name AS name FROM matches WHERE competition_id = ? AND season = ?", (comp_id, season)).fetchall()
            best = max(candidates, key=lambda c: club_similarity(entry["team"], c["name"]), default=None)
            local = (best["id"], best["name"]) if best and club_similarity(entry["team"], best["name"]) >= MATCH_THRESHOLD else None
        if local is not None:
            managers[local[0]] = entry["name"]
    return managers


def team_competition(conn: sqlite3.Connection, team_id: int) -> Optional[int]:
    """The per-match competition (Bundesliga, La Liga, Serie A) a local team id plays its league matches in; None otherwise."""
    from src.competitions.registry import get_competition
    for row in conn.execute(
        "SELECT competition_id, COUNT(*) AS n FROM matches WHERE home_id = ? OR away_id = ? GROUP BY competition_id ORDER BY n DESC",
        (team_id, team_id),
    ):
        comp = get_competition(row["competition_id"])
        if comp.is_domestic and _per_match_squads(comp.id):
            return comp.id
    return None


def manager_performance(conn: sqlite3.Connection, comp_id: int, team_id: int, manager_name: str, season: str = "all") -> Dict[str, Any]:
    """The manager modal outside the PL, in the PL's shape (``/api/teams/manager-performance``): the club's finished
    league matches in which the per-match payload names this manager as its head coach (``coaches``), per opponent."""
    from src.api.european_fixtures import same_person
    seasons = [season] if season != "all" else [r["season"] for r in conn.execute(
        "SELECT DISTINCT season FROM matches WHERE competition_id = ? ORDER BY season", (comp_id,))]
    summary: Dict[int, Dict[str, Any]] = {}
    total = {"matches": 0, "wins": 0, "draws": 0, "losses": 0, "gf": 0, "ga": 0}
    for s in seasons:
        for row, payload in _uefa_player_payloads(conn, comp_id, s):
            home = row["home_id"] == team_id
            if not home and row["away_id"] != team_id:
                continue
            coach = (payload.get("coaches") or {}).get(str(team_id))
            if not coach or not (coach.casefold() == manager_name.casefold() or same_person(coach, manager_name)):
                continue
            scored, conceded = (row["home_score"], row["away_score"]) if home else (row["away_score"], row["home_score"])
            if scored is None or conceded is None:
                continue
            scored, conceded = int(scored), int(conceded)
            opponent_id = int(row["away_id"] if home else row["home_id"])
            item = summary.setdefault(opponent_id, {"opponent_id": opponent_id, "opponent": row["away_name"] if home else row["home_name"],
                                                    "matches": 0, "wins": 0, "draws": 0, "losses": 0, "gf": 0, "ga": 0})
            result = "wins" if scored > conceded else "losses" if scored < conceded else "draws"
            for bucket in (item, total):
                bucket["matches"] += 1
                bucket["gf"] += scored
                bucket["ga"] += conceded
                bucket[result] += 1
    return {"team_id": team_id, "manager_name": manager_name, "season": season, "total": total,
            "opponents": sorted(summary.values(), key=lambda item: str(item["opponent"]).casefold())}


def manager_changes(conn: sqlite3.Connection, comp_id: int, season: str) -> Dict[str, Any]:
    """``/api/teams/manager-changes`` outside the PL, in its shape: a change is a club's first match whose payload names
    another head coach than its previous match (the season's first match is compared with the previous season's last).

    The feeds give no appointment date or interim flag: the match date stands in for the date, the type is
    ``permanent``. A different spelling of the same coach (``D. Ballardini`` / ``Davide Ballardini``) is no change."""
    from src.api.european_fixtures import same_person

    def build():
        seasons = [r["season"] for r in conn.execute(
            "SELECT DISTINCT season FROM matches WHERE competition_id = ? ORDER BY season", (comp_id,))]
        wanted = seasons if season == "all" else [season]
        events: Dict[str, List[Dict[str, Any]]] = {}
        last_coach: Dict[int, str] = {}
        for index, s in enumerate(seasons):
            if s > max(wanted):
                break
            if index:  # a club back after a season or more away starts afresh: no change against an old coach
                played_before = {r["home_id"] for r, _ in _uefa_player_payloads(conn, comp_id, seasons[index - 1])} | \
                                {r["away_id"] for r, _ in _uefa_player_payloads(conn, comp_id, seasons[index - 1])}
                last_coach = {team: coach for team, coach in last_coach.items() if team in played_before}
            for row, payload in _uefa_player_payloads(conn, comp_id, s):
                coaches = payload.get("coaches") or {}
                for team_id, team_name in ((row["home_id"], row["home_name"]), (row["away_id"], row["away_name"])):
                    coach = coaches.get(str(team_id))
                    if not coach:
                        continue
                    previous = last_coach.get(team_id)
                    last_coach[team_id] = coach
                    if s not in wanted or not previous or previous.casefold() == coach.casefold() or same_person(previous, coach):
                        continue
                    events.setdefault(str(row["match_id"]), []).append({
                        "team_id": team_id, "team_name": team_name, "outgoing_manager": previous, "incoming_manager": coach,
                        "appointment_date": row["match_date"], "appointment_type": "permanent", "season": s,
                        "gameweek": row["gameweek"], "effective_match_date": row["kickoff_label"],
                    })
        return {"season": season, "events_by_match": events}
    return _cached(conn, ("manager_changes", comp_id, season), build)


# League team statistics (``team_stats`` payloads) under the Opta names the PL tactics rows use (src/analytics/team_tactics.py)
TEAM_STATS_TO_OPTA = {
    "possession": "possession_percentage", "passes": "total_pass", "shots": "total_scoring_att",
    "shots_on_target": "ontarget_scoring_att", "crosses": "total_cross", "crosses_completed": "accurate_cross",
    "interceptions": "interception", "tackles": "total_tackle", "tackles_won": "won_tackle",
    "clearances": "total_clearance", "fouls": "fk_foul_lost", "corners": "won_corners",
    "yellow_cards": "total_yel_card", "red_cards": "total_red_card",
}


def _team_stats_rows(conn: sqlite3.Connection, comp_id: int, season: str) -> List[Tuple[sqlite3.Row, Dict[str, Any]]]:
    def build():
        rows = conn.execute(
            "SELECT m.*, p.payload FROM external_match_payloads p JOIN matches m ON m.match_id = p.match_id "
            "WHERE m.competition_id = ? AND m.season = ? AND p.provider = ? AND p.kind = 'team_stats' ORDER BY m.match_date, m.match_id",
            (comp_id, season, provider_for(comp_id)),
        ).fetchall()
        return [(r, decode_payload(r["payload"]) or {}) for r in rows]
    return _cached(conn, ("team_stats", comp_id, season), build)


def league_tactics_rows(conn: sqlite3.Connection, comp_id: int) -> Tuple[Dict[int, List[Dict[str, Any]]], Dict[int, str]]:
    """Team-match rows of every stored season in the shape ``team_tactics.load_team_match_rows`` gives for the PL, from
    the league's team statistics: the metrics the feeds have (possession, passes, shots, crosses, tackles, xG ...);
    zone metrics (final third, recoveries by third, PPDA) stay absent, so the profile shows them without a value."""
    def build():
        by_team: Dict[int, List[Dict[str, Any]]] = {}
        names: Dict[int, str] = {}
        seasons = [r["season"] for r in conn.execute("SELECT DISTINCT season FROM matches WHERE competition_id = ?", (comp_id,))]
        for season in seasons:
            for row, payload in _team_stats_rows(conn, comp_id, season):
                if row["home_score"] is None or row["away_score"] is None:
                    continue
                for venue, team_id, team_name, own, other, scored, conceded in (
                    ("home", row["home_id"], row["home_name"], "home", "away", row["home_score"], row["away_score"]),
                    ("away", row["away_id"], row["away_name"], "away", "home", row["away_score"], row["home_score"]),
                ):
                    stats, opp = payload.get(own) or {}, payload.get(other) or {}
                    if not stats:
                        continue
                    metrics = {opta: stats[key] for key, opta in TEAM_STATS_TO_OPTA.items() if stats.get(key) is not None}
                    metrics["goals_for"], metrics["goals_against"] = float(scored), float(conceded)
                    if opp.get("shots") is not None:
                        metrics["shots_conceded"] = opp["shots"]
                    if stats.get("expected_goals") is not None and opp.get("expected_goals") is not None:
                        metrics["xg_for"], metrics["xg_against"] = stats["expected_goals"], opp["expected_goals"]
                    names[team_id] = team_name
                    by_team.setdefault(team_id, []).append(
                        {"match_id": row["match_id"], "season": season, "venue": venue, "metrics": metrics})
        return by_team, names
    return _cached(conn, ("tactics", comp_id), build)


def league_attacking_leaders(conn: sqlite3.Connection, comp_id: int, team_id: int, season: str = "all") -> Dict[str, Any]:
    """``/api/teams/attacking-leaders`` outside the PL: the PL's ranking (``team_attackers.rank_attackers``) over the
    club's per-match player payloads; key passes stand in for shot assists (none of the current feeds has them, so the
    score uses shots, assists and goals and ``has_shot_assists`` is false)."""
    from src.analytics.team_attackers import rank_attackers
    seasons = [season] if season and season != "all" else [
        r["season"] for r in conn.execute("SELECT DISTINCT season FROM matches WHERE competition_id = ?", (comp_id,))]
    players: Dict[str, Dict[str, Any]] = {}
    registry: Dict[str, Dict[str, Any]] = {}
    for s in seasons:
        for row, payload in _uefa_player_payloads(conn, comp_id, s):
            if team_id not in (row["home_id"], row["away_id"]):
                continue
            for e in payload.get("data") or []:
                if str(e.get("team_id")) != str(team_id) or not e.get("played") or not e.get("player_id"):
                    continue
                shooting, passing = e.get("shooting") or {}, e.get("passing") or {}
                stats = players.setdefault(e["player_id"], {"minutes": 0, "appearances": 0, "goals": 0, "assists": 0,
                                                            "shots": 0, "shot_assists": 0})
                minutes = int(e.get("minutes_played") or 0)
                stats["minutes"] += minutes
                stats["appearances"] += int(minutes > 0)
                stats["goals"] += int(shooting.get("goals") or 0)
                stats["assists"] += int(passing.get("assists") or 0)
                stats["shots"] += int(shooting.get("total_shots") or 0)
                stats["shot_assists"] += int(passing.get("key_passes") or 0)
                registry[e["player_id"]] = {"name": e.get("player_name"), "position": e.get("position"),
                                            "photo_url": e.get("photo_url") or registry.get(e["player_id"], {}).get("photo_url")}
    if season and season != "all":  # the squad's photo (Transfermarkt portrait for Serie A) where the payload has none
        for squad in _competition_payloads(conn, comp_id, season, "squad"):
            for p in squad.get("data") or []:
                if p["id"] in registry and not registry[p["id"]].get("photo_url"):
                    registry[p["id"]]["photo_url"] = p.get("photo_url")
    result = rank_attackers(team_id, season or "all", players, registry, None)
    if not any(stats["shot_assists"] for stats in players.values()):  # the feeds carry no key passes: no such column
        result["has_shot_assists"] = False
        for player in result["players"]:
            player["shot_assists"] = None
    if not players:
        result["reason"] = "Bu sezon için oyuncu maç bazlı dakika ve katkı kaydı bulunamadı."
    return result


def _finalize_compare_bucket(acc: Dict[str, Any], market_value_eur: Optional[float]) -> Dict[str, Any]:
    apps = acc["appearances"]
    mins = acc["minutes"]
    goals = acc["goals"]
    assists = acc["assists"]
    ratings = acc["ratings"]
    per90 = lambda v: round((v * 90.0) / mins, 2) if mins > 0 else None
    opt_round = lambda v, dp=2: round(v, dp) if v is not None else None
    goals_conceded = acc.get("goals_conceded")
    saves = acc.get("saves")
    save_pct = (
        round((saves / (saves + goals_conceded)) * 100.0, 1)
        if saves is not None and goals_conceded is not None and (saves + goals_conceded) > 0
        else None
    )
    tot_passes = acc.get("total_passes") or 0
    acc_passes = acc.get("accurate_passes") or 0
    pass_accuracy = round((acc_passes / tot_passes) * 100.0, 1) if tot_passes > 0 else None
    tot_long = acc.get("total_long_balls") or 0
    acc_long = acc.get("accurate_long_balls") or 0
    long_ball_accuracy = round((acc_long / tot_long) * 100.0, 1) if tot_long > 0 else None
    return {
        "appearances": apps,
        "starts": acc["starts"],
        "minutes": mins,
        "minutes_per_match": round(mins / apps, 1) if apps > 0 else None,
        "goals": goals,
        "assists": assists,
        "goals_plus_assists": goals + assists,
        "goals_per_90": per90(goals),
        "assists_per_90": per90(assists),
        "ga_per_90": per90(goals + assists),
        "clean_sheets": acc["clean_sheets"],
        "clean_sheet_pct": round((acc["clean_sheets"] / apps) * 100.0, 1) if apps > 0 else None,
        "goals_conceded": goals_conceded,
        "goals_conceded_per_90": per90(goals_conceded) if goals_conceded is not None else None,
        "win_pct": round((acc["wins"] / apps) * 100.0, 1) if apps > 0 else None,
        "yellow_cards": acc["yellow"],
        "red_cards": acc["red"],
        "cards_per_90": per90(acc["yellow"] + acc["red"]),
        "avg_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "market_value_eur": market_value_eur,
        "expected_goals": opt_round(acc.get("xg")),
        "expected_assists": opt_round(acc.get("xa")),
        "shots": acc.get("shots"),
        "shots_ontarget": acc.get("shots_on_target"),
        "key_passes": acc.get("key_passes"),
        "pass_accuracy": pass_accuracy,
        "long_ball_accuracy": long_ball_accuracy,
        "tackles": acc.get("tackles"),
        "interceptions": acc.get("interceptions"),
        "saves": saves,
        "saves_per_90": per90(saves) if saves is not None else None,
        "save_pct": save_pct,
        "teams": acc["teams"],
        "team_names": acc["team_names"],
    }


def _new_compare_bucket(with_rich: bool = True) -> Dict[str, Any]:
    bucket: Dict[str, Any] = {
        "appearances": 0,
        "starts": 0,
        "minutes": 0,
        "goals": 0,
        "assists": 0,
        "clean_sheets": 0,
        "goals_conceded": 0,
        "wins": 0,
        "yellow": 0,
        "red": 0,
        "ratings": [],
        "teams": [],
        "team_names": [],
    }
    if with_rich:
        bucket.update(
            xg=0.0, xa=0.0, has_xg=False, has_xa=False, shots=0, shots_on_target=0,
            key_passes=0, accurate_passes=0, total_passes=0, accurate_long_balls=0, total_long_balls=0,
            tackles=0, interceptions=0, saves=0,
        )
    return bucket


def build_compare_data(conn: sqlite3.Connection, comp_id: int, comp_key: str, default_season: str) -> Dict[str, Any]:
    """Aggregate player profiles and per-season statistics across all seasons of a competition."""
    season_rows = conn.execute(
        "SELECT DISTINCT season FROM matches WHERE competition_id = ? ORDER BY season DESC",
        (comp_id,),
    ).fetchall()
    seasons = [r["season"] for r in season_rows if r["season"]]
    if not seasons:
        seasons = [default_season]

    club_logos: Dict[int, Optional[str]] = {}
    local_teams_by_season: Dict[str, Dict[str, Tuple[int, str]]] = {}
    for row in conn.execute(
        "SELECT home_id, home_name, home_logo, away_id, away_name, away_logo FROM matches WHERE competition_id = ?",
        (comp_id,),
    ):
        if row["home_id"] is not None and row["home_logo"]:
            club_logos[int(row["home_id"])] = row["home_logo"]
        if row["away_id"] is not None and row["away_logo"]:
            club_logos[int(row["away_id"])] = row["away_logo"]

    for s in seasons:
        local_teams_by_season[s] = _local_team_ids(conn, comp_id, s)

    profiles_map: Dict[str, Dict[str, Any]] = {}
    squad_rows = [(s, payload) for s in sorted(seasons) for payload in _competition_payloads(conn, comp_id, s, "squad")]
    for s, payload in squad_rows:
        p_team = payload.get("team") or {}
        local_id, local_name = local_teams_by_season.get(s, {}).get(p_team.get("id", ""), (None, p_team.get("name", "")))
        for p in payload.get("data") or []:
            pid = str(p.get("id") or "")
            if not pid:
                continue
            mv = _market_value(p.get("market_value"))
            existing = profiles_map.get(pid, {})
            profiles_map[pid] = {
                "id": pid,
                "name": p.get("name") or existing.get("name") or "",
                "position": p.get("position") or existing.get("position") or "M",
                "teamId": local_id if local_id is not None else existing.get("teamId"),
                "teamName": local_name or existing.get("teamName") or "",
                "teamBadge": club_logos.get(local_id) if local_id is not None else existing.get("teamBadge"),
                "shirt": (p.get("current_team") or {}).get("jersey_number") or existing.get("shirt"),
                "country": p.get("nationality") or existing.get("country"),
                "age": p.get("age") or existing.get("age"),
                "photo_url": _newest_photo(existing.get("photo_url"), p.get("photo_url") or _uefa_photo_fallback(comp_id, s, pid)),
                "market_value_eur": mv["market_value_eur"] if mv else existing.get("market_value_eur"),
                "market_value_formatted": mv["formatted"] if mv else existing.get("market_value_formatted"),
                "tm_id": p.get("tm_id") or existing.get("tm_id"),
            }

    stats_rows = conn.execute(
        "SELECT m.season, m.home_id, m.home_name, m.home_score, m.away_id, m.away_name, m.away_score, p.payload "
        "FROM external_match_payloads p JOIN matches m ON m.match_id = p.match_id "
        "WHERE m.competition_id = ? AND p.provider = ? AND p.kind = 'player_stats' ORDER BY m.match_date ASC, m.match_id ASC",
        (comp_id, provider_for(comp_id)),
    ).fetchall()

    raw_acc: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for row in stats_rows:
        s = row["season"]
        teams_map = local_teams_by_season.get(s, {})
        for e in (decode_payload(row["payload"]) or {}).get("data") or []:
            if not e.get("played") or not e.get("player_id"):
                continue
            pid = str(e["player_id"])
            p_team_id = e.get("team_id")
            local_id, local_name = teams_map.get(p_team_id, (None, ""))
            if pid not in profiles_map:
                profiles_map[pid] = {
                    "id": pid,
                    "name": e.get("player_name") or "",
                    "position": e.get("position") or "M",
                    "teamId": local_id,
                    "teamName": local_name,
                    "teamBadge": club_logos.get(local_id) if local_id is not None else None,
                    "shirt": None,
                    "country": None,
                    "age": None,
                    "photo_url": e.get("photo_url") or _uefa_photo_fallback(comp_id, s, pid),
                    "market_value_eur": None,
                    "market_value_formatted": None,
                }
            else:
                cand_photo = e.get("photo_url") or _uefa_photo_fallback(comp_id, s, pid)
                if cand_photo:
                    profiles_map[pid]["photo_url"] = _newest_photo(profiles_map[pid].get("photo_url"), cand_photo)

            is_home = local_id is not None and local_id == row["home_id"]
            is_away = local_id is not None and local_id == row["away_id"]
            team_score = row["home_score"] if is_home else (row["away_score"] if is_away else None)
            opp_score = row["away_score"] if is_home else (row["home_score"] if is_away else None)

            shooting = e.get("shooting") or {}
            passing = e.get("passing") or {}
            defending = e.get("defending") or {}
            general = e.get("general") or {}
            gk = e.get("goalkeeping") or {}
            mins = int(e.get("minutes_played") or 0)

            for bucket_key in (s, "all"):
                b = raw_acc.setdefault(pid, {}).setdefault(bucket_key, _new_compare_bucket(True))
                b["appearances"] += 1
                if e.get("started"):
                    b["starts"] += 1
                b["minutes"] += mins
                b["goals"] += int(shooting.get("goals") or 0)
                b["assists"] += int(passing.get("assists") or 0)
                b["yellow"] += int(general.get("yellow_cards") or 0)
                b["red"] += int(general.get("red_cards") or 0)
                if opp_score is not None and float(opp_score) == 0.0 and mins >= 60:
                    b["clean_sheets"] += 1
                if opp_score is not None and mins > 0:
                    b["goals_conceded"] += int(float(opp_score))
                if team_score is not None and opp_score is not None and float(team_score) > float(opp_score):
                    b["wins"] += 1
                scored = score_external_player_entry(e, team_score, opp_score, e.get("position"))
                if scored is not None:
                    b["ratings"].append(float(scored["overall"]))
                if shooting.get("expected_goals") is not None:
                    b["has_xg"] = True
                    b["xg"] += float(shooting["expected_goals"])
                if shooting.get("expected_assists") is not None or passing.get("expected_assists") is not None:
                    b["has_xa"] = True
                    b["xa"] += float(shooting.get("expected_assists") or passing.get("expected_assists") or 0)
                b["shots"] += int(shooting.get("total_shots") or 0)
                b["shots_on_target"] += int(shooting.get("shots_on_target") or 0)
                b["key_passes"] += int(passing.get("key_passes") or 0)
                b["accurate_passes"] += int(passing.get("accurate_passes") or 0)
                b["total_passes"] += int(passing.get("total_passes") or 0)
                b["accurate_long_balls"] += int(passing.get("accurate_long_balls") or 0)
                b["total_long_balls"] += int(passing.get("total_long_balls") or 0)
                b["tackles"] += int(defending.get("tackles") or 0)
                b["interceptions"] += int(defending.get("interceptions") or 0)
                b["saves"] += int(gk.get("saves") or 0)
                if local_id is not None and local_id not in b["teams"]:
                    b["teams"].append(local_id)
                if local_name and local_name not in b["team_names"]:
                    b["team_names"].append(local_name)

    averages: Dict[str, Dict[str, Any]] = {}
    for pid, season_buckets in raw_acc.items():
        mv = profiles_map.get(pid, {}).get("market_value_eur")
        averages[pid] = {}
        for skey, b in season_buckets.items():
            if not b.get("has_xg"):
                b["xg"] = None
            if not b.get("has_xa"):
                b["xa"] = None
            averages[pid][skey] = _finalize_compare_bucket(b, mv)

    # Players of the current season first (the compare page opens on the first two), like the Premier League; every
    # player has an "all" bucket, so only the season itself counts. Before a season's first match, the newest season
    # with data stands in.
    current = next((s for s in seasons if any(s in a for a in averages.values())), default_season)

    def _sort_key(p: Dict[str, Any]) -> Tuple[int, float, int, int, str]:
        p_avgs = averages.get(str(p["id"]), {})
        active = 1 if current in p_avgs else 0
        mv = float(p.get("market_value_eur") or 0.0)
        ga = (p_avgs.get(current) or p_avgs.get("all") or {}).get("goals_plus_assists", 0)
        apps = (p_avgs.get(current) or p_avgs.get("all") or {}).get("appearances", 0)
        return (-active, -mv, -int(ga), -int(apps), str(p.get("name") or ""))

    profiles = sorted(profiles_map.values(), key=_sort_key)
    all_seasons = seasons + (["all"] if "all" not in seasons else [])
    return {
        "competition": comp_key,
        "seasons": all_seasons,
        "profiles": profiles,
        "averages": averages,
    }
