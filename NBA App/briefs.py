"""The Daily Brief: analysis Hoops Desk writes for itself from scores and standings.

Every finding gets an importance score, so the biggest story of the day leads.
Nothing is stored: the brief is rebuilt from ESPN data (cached 15 minutes), which
keeps it working on a free host whose disk resets.
"""
from datetime import date, timedelta

import scores
from feeds import CACHE, _now

BRIEF_TTL = 15 * 60
PYTHAG_EXP = 14          # standard exponent for NBA "expected" win percentage


# ---------------------------------------------------------------- helpers
def _ymd(d):
    return d.strftime("%Y%m%d")


def _rec(w, l):
    return f"{w}-{l}"


def _pct(w, l):
    return w / (w + l) if w + l else 0.0


def _parse_rec(s):
    try:
        w, l = s.split("-")[:2]
        return int(w), int(l)
    except (ValueError, AttributeError):
        return None


def _ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _conf_short(name):
    return "East" if name.startswith("East") else "West" if name.startswith("West") else name


def _finding(section, score, title, text, teams):
    return {"section": section, "score": round(score, 1), "title": title, "text": text, "teams": teams}


# ---------------------------------------------------------------- the pieces
def _latest_results(day):
    """The most recent day (today or yesterday) with finished games."""
    for back in (0, 1, 2):
        d = day - timedelta(days=back)
        data = scores.get_scores(_ymd(d))
        done = [g for g in data["games"] if g["state"] == "post"]
        if done:
            return d, done
    return None, []


def _game_notes(games, team):
    out, results = [], []
    for g in games:
        try:
            a, h = int(g["away"]["score"]), int(g["home"]["score"])
        except (TypeError, ValueError):
            continue
        win, lose = (g["away"], g["home"]) if a > h else (g["home"], g["away"])
        ws, ls = max(a, h), min(a, h)
        margin = ws - ls
        ot = "OT" in (g.get("detail") or "")
        results.append({"winner": win["abbr"], "loser": lose["abbr"], "w_name": win["name"], "l_name": lose["name"],
                        "score": f"{ws}–{ls}", "margin": margin, "ot": ot, "link": g.get("link", ""),
                        "home": g["home"]["abbr"]})
        wr, lr = _parse_rec(win["record"]), _parse_rec(lose["record"])
        if wr and lr:
            # records on the scoreboard include this game; step back to how they came in
            w_in, l_in = (wr[0] - 1, wr[1]), (lr[0], lr[1] - 1)
            gap = _pct(*l_in) - _pct(*w_in)
            if gap >= 0.15 and sum(w_in) >= 5 and sum(l_in) >= 5:
                out.append(_finding("Last night", 40 + gap * 100, f"Upset: {win['name']} over {lose['name']}",
                                    f"The {win['name']} ({_rec(*w_in)} coming in) beat the {lose['name']} "
                                    f"({_rec(*l_in)}) {ws}–{ls}.", [win["abbr"], lose["abbr"]]))
        if ot or margin <= 2:
            out.append(_finding("Last night", 26 + (4 if ot else 0), f"Thriller: {win['name']} {ws}, {lose['name']} {ls}",
                                f"The {win['name']} edged the {lose['name']} by {margin}"
                                f"{' in overtime' if ot else ''}.", [win["abbr"], lose["abbr"]]))
        if margin >= 20:
            out.append(_finding("Last night", 12 + margin / 2, f"Blowout: {win['name']} by {margin}",
                                f"The {win['name']} routed the {lose['name']} {ws}–{ls}.", [win["abbr"], lose["abbr"]]))
    return out, results


def _streaks(teams):
    out = []
    for t in teams.values():
        s = t["streak"] or ""
        if len(s) < 2 or not s[1:].isdigit():
            continue
        n = int(s[1:])
        if n < 5:
            continue
        place = f"{_ordinal(t['seed'])} in the {_conf_short(t['conf'])}"
        if s[0] == "W":
            out.append(_finding("Hot and cold", 10 + n * 6, f"{t['short']} have won {n} straight",
                                f"The {t['short']} have won {n} in a row and sit {place} at {_rec(t['w'], t['l'])}.",
                                [t["abbr"]]))
        else:
            out.append(_finding("Hot and cold", 8 + n * 5, f"{t['short']} have lost {n} straight",
                                f"The {t['short']} have dropped {n} in a row and are {place} at {_rec(t['w'], t['l'])}.",
                                [t["abbr"]]))
    for t in teams.values():
        l10 = _parse_rec(t["l10"])
        if l10 and l10[0] >= 9:
            out.append(_finding("Hot and cold", 22, f"{t['short']} are {t['l10']} in their last 10",
                                f"Few teams are rolling like the {t['short']}: {t['l10']} over their last 10 games.",
                                [t["abbr"]]))
    return out


def _week(day, teams):
    """Each team's record and average margin over the last 7 days."""
    tally = {}
    for back in range(1, 8):
        for g in scores.get_scores(_ymd(day - timedelta(days=back)))["games"]:
            if g["state"] != "post":
                continue
            try:
                a, h = int(g["away"]["score"]), int(g["home"]["score"])
            except (TypeError, ValueError):
                continue
            for side, mine, theirs in ((g["away"], a, h), (g["home"], h, a)):
                t = tally.setdefault(side["abbr"], {"w": 0, "l": 0, "pm": 0})
                t["w" if mine > theirs else "l"] += 1
                t["pm"] += mine - theirs
    rows = [{"abbr": k, "w": v["w"], "l": v["l"], "margin": round(v["pm"] / (v["w"] + v["l"]), 1),
             "name": teams.get(k, {}).get("short", k)} for k, v in tally.items() if v["w"] + v["l"] >= 3]
    rows.sort(key=lambda r: (_pct(r["w"], r["l"]), r["w"] - r["l"], r["margin"]), reverse=True)
    out = []
    if rows:
        b = rows[0]
        out.append(_finding("Week in review", 30 + b["margin"], f"Team of the week: {b['name']}",
                            f"The {b['name']} went {_rec(b['w'], b['l'])} over the last seven days, "
                            f"{'winning' if b['margin'] >= 0 else 'losing'} by {abs(b['margin'])} points a game.",
                            [b["abbr"]]))
        w = rows[-1]
        if w["abbr"] != b["abbr"]:
            out.append(_finding("Week in review", 20 - w["margin"] / 2, f"Rough week: {w['name']}",
                                f"The {w['name']} went {_rec(w['w'], w['l'])} in the last seven days, "
                                f"{'losing' if w['margin'] < 0 else 'winning'} by {abs(w['margin'])} a game.",
                                [w["abbr"]]))
    return out, rows


def _gap(a, b):
    """Games separating team a (ahead) from team b."""
    return ((a["w"] - b["w"]) + (b["l"] - a["l"])) / 2


def _races(confs):
    out, lines = [], []
    for c in confs:
        t = c["teams"]
        if len(t) < 11:
            continue
        cs = _conf_short(c["name"])
        for hi, lo, label, base in ((1, 2, "the top seed", 28), (6, 7, "the last guaranteed playoff spot", 30),
                                    (10, 11, "the last play-in spot", 24)):
            a, b = t[hi - 1], t[lo - 1]
            g = _gap(a, b)
            lines.append({"conf": cs, "line": label, "ahead": a["short"], "behind": b["short"], "gap": g,
                          "ahead_rec": _rec(a["w"], a["l"]), "behind_rec": _rec(b["w"], b["l"])})
            if g <= 1.5:
                gtxt = ("tied" if g == 0 else "half a game apart" if g == 0.5
                        else f"{g:g} game{'s' if g != 1 else ''} apart")
                out.append(_finding("Playoff race", base + (1.5 - g) * 8, f"{cs}: race for {label}",
                                    f"The {a['short']} ({_rec(a['w'], a['l'])}, {_ordinal(hi)}) and "
                                    f"{b['short']} ({_rec(b['w'], b['l'])}, {_ordinal(lo)}) are {gtxt}.",
                                    [a["abbr"], b["abbr"]]))
    return out, lines


def _luck(teams):
    """Record versus point margin (Pythagorean expectation)."""
    out = []
    for t in teams.values():
        g = t["w"] + t["l"]
        if g < 15 or not t["pf"] or not t["pa"]:
            continue
        exp = t["pf"] ** PYTHAG_EXP / (t["pf"] ** PYTHAG_EXP + t["pa"] ** PYTHAG_EXP)
        delta = t["w"] - exp * g
        if abs(delta) < 2.5:
            continue
        ew = round(exp * g)
        if delta > 0:
            out.append(_finding("Better or worse than they look", 14 + delta * 4, f"{t['short']} are winning close games",
                                f"The {t['short']} are {_rec(t['w'], t['l'])}, but their scoring margin "
                                f"({t['pf']:.1f} for, {t['pa']:.1f} against) fits a team with about {ew} wins. "
                                f"Expect some regression.", [t["abbr"]]))
        else:
            out.append(_finding("Better or worse than they look", 14 - delta * 4, f"{t['short']} are better than {_rec(t['w'], t['l'])}",
                                f"The {t['short']} have outplayed their record: their margin "
                                f"({t['pf']:.1f} for, {t['pa']:.1f} against) fits about {ew} wins, not {t['w']}.",
                                [t["abbr"]]))
    return out


def _leaders(confs):
    tops = [(_conf_short(c["name"]), c["teams"][0]) for c in confs if c["teams"]]
    if not tops:
        return []
    text = "; ".join(f"the {t['short']} ({_rec(t['w'], t['l'])}) lead the {cs}" for cs, t in tops)
    return [_finding("Standings", 11, "Conference leaders", text[0].upper() + text[1:] + ".", [t["abbr"] for _, t in tops])]


# ---------------------------------------------------------------- assemble
def get_brief(force=False):
    def build():
        today = scores.get_scores()
        day = date.fromisoformat(today["date"]) if today.get("date") else date.today()
        st = scores.get_standings()
        teams = {t["abbr"]: t for c in st["conferences"] for t in c["teams"]}

        res_day, games = _latest_results(day)
        notes, results = _game_notes(games, teams)
        week_f, week_rows = _week(day + timedelta(days=1), teams)
        race_f, race_lines = _races(st["conferences"])
        findings = notes + _streaks(teams) + week_f + race_f + _luck(teams) + _leaders(st["conferences"])
        findings.sort(key=lambda f: f["score"], reverse=True)

        return {
            "date": day.isoformat(),
            "results_date": res_day.isoformat() if res_day else None,
            "headline": findings[0]["title"] if findings else "No games to analyze yet",
            "top": findings[:5],
            "findings": findings,
            "results": results,
            "week": week_rows,
            "races": race_lines,
            "updated": _now(),
        }

    return CACHE.get(("brief",), BRIEF_TTL, build, force)
