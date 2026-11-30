"""Scores and standings from ESPN's public JSON endpoints."""
import json
import re
from datetime import datetime, timedelta, timezone

from feeds import CACHE, _now, fetch, safe_url

SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard"
STANDINGS = "https://site.api.espn.com/apis/v2/sports/basketball/nba/standings"

# ESPN team codes that differ from the app's (teams.py)
ESPN_ABBR = {"SA": "SAS", "NY": "NYK", "GS": "GSW", "NO": "NOP", "UTAH": "UTA", "WSH": "WAS"}
SCORES_TTL = 30          # seconds; short so live games stay current
STANDINGS_TTL = 10 * 60


def _abbr(team):
    a = team.get("abbreviation", "")
    return ESPN_ABBR.get(a, a)


def _logo(team):
    if team.get("logo"):
        return safe_url(team["logo"])
    logos = team.get("logos") or []
    return safe_url(logos[0].get("href")) if logos else ""


def _side(comp, state):
    t = comp["team"]
    return {
        "abbr": _abbr(t),
        "name": t.get("shortDisplayName") or t.get("name") or "",
        "full": t.get("displayName") or "",
        "score": comp.get("score") if state != "pre" else None,
        "record": ((comp.get("records") or [{}])[0]).get("summary", ""),
        "logo": _logo(t),
        "winner": bool(comp.get("winner")),
    }


def _game(e):
    c = e["competitions"][0]
    st = e["status"]["type"]
    state = st.get("state", "pre")            # pre | in | post
    sides = {x.get("homeAway"): x for x in c["competitors"]}
    home, away = _side(sides["home"], state), _side(sides["away"], state)
    tv = sorted({n for b in c.get("broadcasts", []) for n in b.get("names", [])})
    links = [l.get("href") for l in e.get("links", []) if l.get("href")]
    return {
        "id": e.get("id"),
        "start": e.get("date"),
        "state": state,
        "detail": st.get("shortDetail") or st.get("detail") or "",
        "home": home,
        "away": away,
        "tv": ", ".join(tv),
        "link": safe_url(links[0]) if links else "",
        "teams": [away["abbr"], home["abbr"]],
    }


def get_scores(date=None, force=False):
    """date: 'YYYYMMDD' or None for ESPN's current game day."""
    if date and not re.fullmatch(r"\d{8}", date):
        raise ValueError("date must be YYYYMMDD")

    def build():
        data = json.loads(fetch(SCOREBOARD + (f"?dates={date}" if date else "")))
        games = [_game(e) for e in data.get("events", [])]
        order = {"in": 0, "pre": 1, "post": 2}
        games.sort(key=lambda g: (order.get(g["state"], 3), g["start"] or ""))
        day = f"{date[:4]}-{date[4:6]}-{date[6:]}" if date else (data.get("day") or {}).get("date")
        if not day and games:
            day = games[0]["start"][:10]
        return {"date": day, "games": games, "live": any(g["state"] == "in" for g in games),
                "updated": _now()}

    # Days that ended two or more days ago don't change; keep them much longer.
    old = (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y%m%d")
    ttl = 6 * 3600 if date and date <= old else SCORES_TTL
    return CACHE.get(("scores", date or "today"), ttl, build, force)


def _int(v, default=0):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def _float(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def get_standings(force=False):
    def build():
        data = json.loads(fetch(STANDINGS))
        confs = []
        for conf in data.get("children", []):
            rows = []
            for entry in conf.get("standings", {}).get("entries", []):
                t = entry["team"]
                s = {x.get("name"): x.get("displayValue") for x in entry.get("stats", [])}
                rows.append({
                    "abbr": _abbr(t),
                    "name": t.get("displayName", ""),
                    "short": t.get("shortDisplayName") or t.get("name", ""),
                    "logo": _logo(t),
                    "seed": _int(s.get("playoffSeed"), 99),
                    "w": _int(s.get("wins")),
                    "l": _int(s.get("losses")),
                    "pct": s.get("winPercent", ""),
                    "gb": s.get("gamesBehind", ""),
                    "streak": s.get("streak", ""),
                    "l10": s.get("Last Ten Games", ""),
                    "home": s.get("Home", ""),
                    "road": s.get("Road", ""),
                    "diff": s.get("differential", ""),
                    "pf": _float(s.get("avgPointsFor")),
                    "pa": _float(s.get("avgPointsAgainst")),
                    "conf": conf.get("name", ""),
                })
            rows.sort(key=lambda r: (r["seed"], -r["w"]))
            confs.append({"name": conf.get("name", ""), "teams": rows})
        return {"conferences": confs, "updated": _now()}

    return CACHE.get(("standings",), STANDINGS_TTL, build, force)
