# File: core/greatest_teams_view.py
"""History > Greatest Teams: every team season on file, comparable across eras.

Pure functions over league_history.json (and player_careers.json for the season card), no Flask. Every season is
read against its own league average (owner's pick, 2026-12-01): a defense that allows 6 points fewer than its
league is as good in 2003 as in 2025. Seasons archived since 2026-12-01 carry `team_seasons` (ratings per 100
possessions, the roster's lines for that team); older ones only their standings, so they use points per game
against the league ('est': no pace data).
"""
from core.config import CONFIG
from core.history_view import CHAMPION_LABEL, FINALS_LABEL, playoff_label, season_years, year_for

# Season awards in league_history.json `premi` -> label on the card (single winners, then team selections).
AWARD_LABELS = (("mvp", "MVP"), ("dpoy", "Defensive Player"), ("roy", "Rookie of the Year"),
                ("sesto_uomo", "Sixth Man"), ("mip", "Most Improved"))
TEAM_AWARD_LABELS = (("all_nba_1st", "All-League 1st"), ("all_nba_2nd", "All-League 2nd"),
                     ("all_nba_3rd", "All-League 3rd"), ("all_defensive", "All-Defensive 1st"),
                     ("all_defensive_2nd", "All-Defensive 2nd"), ("all_rookie", "All-Rookie"))


def _num(value):
    return value if isinstance(value, (int, float)) else None


def _r(value, digits=1):
    return None if value is None else round(value, digits)


def _entries(history):
    return [e for e in history or [] if isinstance(e, dict) and e.get("stagione")]


def _label(year):
    return f"{year}-{(year + 1) % 100:02d}" if year else None


def _period(year):
    return f"{year // 10 * 10}s" if year else "Unknown"


def _league_means(standings):
    """Mean ppg / oppg of a season's standings (None when the season has no points on file)."""
    standings = [s for s in standings if isinstance(s, dict)]
    ppg = [s["ppg"] for s in standings if _num(s.get("ppg")) is not None]
    oppg = [s["oppg"] for s in standings if _num(s.get("oppg")) is not None]
    return (sum(ppg) / len(ppg) if ppg else None, sum(oppg) / len(oppg) if oppg else None)


def _row(entry, standing, year, user_team):
    """One team season, or None when it has no record."""
    team = standing.get("team")
    w, l = _num(standing.get("wins")), _num(standing.get("losses"))
    if not team or w is None or l is None or not (w + l):
        return None
    raw_round = str(standing.get("playoff_round") or "")
    arch = (entry.get("team_seasons") or {}).get(team)
    row = {"season": entry["stagione"], "year": year, "label": _label(year), "team": team, "w": w, "l": l,
           "win_pct": round(w / (w + l), 3), "seed": _num(standing.get("conf_seed")), "playoff": playoff_label(raw_round),
           "champion": raw_round.startswith(CHAMPION_LABEL) or entry.get("campione") == team,
           "finals": raw_round.startswith(FINALS_LABEL), "is_user_team": bool(user_team) and team == user_team,
           "period": _period(year)}
    if arch:
        row.update({"net": arch.get("net"), "off": arch.get("rel_ortg"), "dfn": arch.get("rel_drtg"), "est": False,
                    "ortg": arch.get("ortg"), "drtg": arch.get("drtg"), "pace": arch.get("pace")})
        return row
    lg_ppg, lg_oppg = _league_means(entry.get("standings") or [])
    ppg, oppg = _num(standing.get("ppg")), _num(standing.get("oppg"))
    diff = _num(standing.get("diff"))
    if diff is None and ppg is not None and oppg is not None:
        diff = ppg - oppg
    row.update({"net": _r(diff), "off": _r(ppg - lg_ppg) if ppg is not None and lg_ppg is not None else None,
                "dfn": _r(lg_oppg - oppg) if oppg is not None and lg_oppg is not None else None, "est": True,
                "ortg": None, "drtg": None, "pace": None})
    return row


def greatest_teams_view(history, user_team, starting_year=None):
    """{'rows': every team season with its era-relative numbers, 'periods': the decades on file, 'board_size'}."""
    entries = _entries(history)
    years = season_years(entries)
    rows = []
    for entry in entries:
        year = entry.get("anno") or year_for(entry["stagione"], years, starting_year)
        for standing in entry.get("standings") or []:
            if isinstance(standing, dict):
                row = _row(entry, standing, year, user_team)
                if row:
                    rows.append(row)
    periods = sorted({r["period"] for r in rows if r["period"] != "Unknown"})
    if any(r["period"] == "Unknown" for r in rows):
        periods.append("Unknown")
    return {"rows": rows, "periods": [{"id": p, "label": p} for p in periods],
            "board_size": CONFIG.HISTORY.GREATEST_BOARD_SIZE}


def _career_lines(careers, season, team):
    """Roster lines of an old season from the careers: players whose record for `season` has `team` as his team
    (his whole season, not split by team)."""
    out = []
    for raw in (careers or {}).values():
        for rec in raw or []:
            if not isinstance(rec, dict) or rec.get("stagione") != season or rec.get("squadra") != team:
                continue
            full = rec.get("full_rs") or {}
            gp = full.get("gp") or rec.get("gp") or rec.get("partite_giocate_rs") or 0
            if not gp:
                continue
            old = rec.get("stats_rs") or {}
            per_game = (lambda k, old_k: _r(full[k] / gp) if k in full else _num(old.get(old_k)))
            ts_den = 2 * (full.get("fga", 0) + CONFIG.ANALYTICS.FTA_WEIGHT * full.get("fta", 0)) if full else 0
            out.append({"name": rec.get("nome"), "pos": rec.get("ruolo"), "gp": gp,
                        "min": _r(full.get("min")) if full else None,
                        "mpg": _r(full["min"] / gp) if full.get("min") else None,
                        "pts_pg": per_game("pts", "ppg"), "reb_pg": per_game("reb", "rpg"),
                        "ast_pg": per_game("ast", "apg"),
                        "ts_pct": _r(100 * full["pts"] / ts_den) if ts_den else None,
                        "bpm": full.get("bpm"), "vorp": full.get("vorp"), "ws": full.get("ws")})
    out.sort(key=lambda p: (-(p["min"] or 0), -(p["pts_pg"] or 0), p["name"] or ""))
    return out[:CONFIG.HISTORY.GREATEST_ROSTER_LINES]


def _awards(entry, names):
    """Season awards won by the given players: [{'award', 'player'}], single awards first."""
    premi = entry.get("premi") or {}
    out = []
    for key, label in AWARD_LABELS:
        winner = premi.get(key)
        if isinstance(winner, str) and winner in names:
            out.append({"award": label, "player": winner})
    finals_mvp = entry.get("mvp_finali")
    if isinstance(finals_mvp, str) and finals_mvp in names:
        out.append({"award": "Finals MVP", "player": finals_mvp})
    for key, label in TEAM_AWARD_LABELS:
        for name in premi.get(key) or []:
            if name in names:
                out.append({"award": label, "player": name})
    return out


def team_season_card(history, careers, season, team, user_team, starting_year=None):
    """One team season for its card: the row, raw / relative / league numbers, the roster lines and the awards its
    players won; None when that team season is not on file."""
    entries = _entries(history)
    entry = next((e for e in entries if e["stagione"] == season), None)
    if entry is None:
        return None
    standing = next((s for s in entry.get("standings") or [] if isinstance(s, dict) and s.get("team") == team), None)
    if standing is None:
        return None
    years = season_years(entries)
    year = entry.get("anno") or year_for(season, years, starting_year)
    row = _row(entry, standing, year, user_team)
    if row is None:
        return None
    arch = (entry.get("team_seasons") or {}).get(team)
    lg_ppg, lg_oppg = _league_means(entry.get("standings") or [])
    if arch:
        numbers = {k: arch.get(k) for k in ("ortg", "drtg", "pace", "net", "mov", "ppg", "oppg", "rel_ortg",
                                            "rel_drtg", "rel_ppg", "rel_oppg", "lg_ortg", "lg_drtg", "lg_ppg",
                                            "lg_pace", "po_w", "po_l")}
        players, split = list(arch.get("players") or []), True
    else:
        ppg, oppg = _num(standing.get("ppg")), _num(standing.get("oppg"))
        numbers = {"ppg": ppg, "oppg": oppg, "mov": row["net"], "rel_ppg": row["off"], "rel_oppg": row["dfn"],
                   "lg_ppg": _r(lg_ppg), "lg_oppg": _r(lg_oppg)}
        players, split = _career_lines(careers, season, team), False
    names = {p["name"] for p in players if p.get("name")}
    return {"row": row, "numbers": numbers, "players": players, "players_split": split,
            "awards": _awards(entry, names)}
