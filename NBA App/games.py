"""In-depth analysis of each finished game, built from ESPN's box score and play-by-play.

For every game it works out how the game unfolded (quarters, leads, runs, ties, the
closing minutes, comebacks), why the winner won (the "four factors" plus paint, fast
break, bench and three-point margins), who stood out (Hollinger game score and notable
lines), and what it means (records, standings, season series), then writes it up.
"""
import concurrent.futures as cf
import json
from datetime import date, timedelta

import scores
from feeds import CACHE, _now, fetch, safe_url
from scores import ESPN_ABBR

SUMMARY = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={}"
FINAL_TTL = 12 * 3600
LIVE_TTL = 30
REG_SECONDS = 48 * 60


# ---------------------------------------------------------------- small helpers
def _num(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _made_att(v):
    try:
        m, a = v.split("-")
        return int(m), int(a)
    except (ValueError, AttributeError):
        return 0, 0


def _clock_secs(s):
    s = str(s or "0")
    if ":" in s:
        m, sec = s.split(":")
        return int(m) * 60 + float(sec)
    return _num(s)


def _elapsed(period, clock):
    if period <= 4:
        return (period - 1) * 720 + (720 - _clock_secs(clock))
    return REG_SECONDS + (period - 5) * 300 + (300 - _clock_secs(clock))


def _period_name(p):
    return {1: "1st quarter", 2: "2nd quarter", 3: "3rd quarter", 4: "4th quarter"}.get(p, "overtime" if p == 5 else f"{p - 4}OT")


def _pct(x):
    return f"{x * 100:.1f}%"


def _abbr(t):
    a = t.get("abbreviation", "")
    return ESPN_ABBR.get(a, a)


def _pl(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def _poss(name):
    """Team possessive: Suns' (plural) but Jazz's, Heat's, Magic's."""
    return f"{name}'" if name.endswith("s") and not name.endswith("zz") else f"{name}'s"


# ---------------------------------------------------------------- parsing
def _teams(d):
    comp = d["header"]["competitions"][0]
    status = comp.get("status", {}).get("type", {})
    out = {}
    for c in comp["competitors"]:
        t = c["team"]
        rec = next((r.get("summary") for r in c.get("record", []) if r.get("type") in ("total", None)), "")
        out[c["homeAway"]] = {
            "id": t.get("id"), "abbr": _abbr(t),
            "name": t.get("shortDisplayName") or t.get("name") or t.get("displayName", ""),
            "full": t.get("displayName", ""),
            "logo": safe_url((t.get("logos") or [{}])[0].get("href") or t.get("logo")),
            "score": int(_num(c.get("score"))), "winner": bool(c.get("winner")), "record": rec or "",
            "quarters": [int(_num(l.get("displayValue"))) for l in c.get("linescores", [])],
        }
    return out, status, comp


def _team_stats(d, teams):
    by_id = {t["id"]: side for side, t in teams.items()}
    out = {}
    for t in d["boxscore"]["teams"]:
        side = by_id.get(t["team"]["id"])
        s = {x.get("name"): x.get("displayValue") for x in t.get("statistics", [])}
        fgm, fga = _made_att(s.get("fieldGoalsMade-fieldGoalsAttempted"))
        tpm, tpa = _made_att(s.get("threePointFieldGoalsMade-threePointFieldGoalsAttempted"))
        ftm, fta = _made_att(s.get("freeThrowsMade-freeThrowsAttempted"))
        out[side] = {
            "fgm": fgm, "fga": fga, "tpm": tpm, "tpa": tpa, "ftm": ftm, "fta": fta,
            "reb": int(_num(s.get("totalRebounds"))), "oreb": int(_num(s.get("offensiveRebounds"))),
            "dreb": int(_num(s.get("defensiveRebounds"))), "ast": int(_num(s.get("assists"))),
            "stl": int(_num(s.get("steals"))), "blk": int(_num(s.get("blocks"))),
            "tov": int(_num(s.get("totalTurnovers") or s.get("turnovers"))),
            "fb": int(_num(s.get("fastBreakPoints"))), "paint": int(_num(s.get("pointsInPaint"))),
            "fouls": int(_num(s.get("fouls"))), "lead_changes": int(_num(s.get("leadChanges"))),
        }
    return out


def _players(d, teams):
    by_id = {t["id"]: side for side, t in teams.items()}
    out = {"home": [], "away": []}
    for block in d["boxscore"].get("players", []):
        side = by_id.get(block["team"]["id"])
        if side is None or not block.get("statistics"):
            continue
        st = block["statistics"][0]
        keys = st.get("names") or st.get("keys") or []
        for a in st.get("athletes", []):
            row = {"name": a["athlete"].get("displayName", ""), "short": a["athlete"].get("shortName", ""),
                   "starter": bool(a.get("starter")), "dnp": bool(a.get("didNotPlay")) or not a.get("stats"),
                   "reason": a.get("reason", "")}
            if not row["dnp"]:
                v = dict(zip(keys, a["stats"]))
                fgm, fga = _made_att(v.get("FG"))
                tpm, tpa = _made_att(v.get("3PT"))
                ftm, fta = _made_att(v.get("FT"))
                row.update({
                    "min": int(_num(v.get("MIN"))), "pts": int(_num(v.get("PTS"))),
                    "fgm": fgm, "fga": fga, "tpm": tpm, "tpa": tpa, "ftm": ftm, "fta": fta,
                    "reb": int(_num(v.get("REB"))), "oreb": int(_num(v.get("OREB"))), "dreb": int(_num(v.get("DREB"))),
                    "ast": int(_num(v.get("AST"))), "stl": int(_num(v.get("STL"))), "blk": int(_num(v.get("BLK"))),
                    "tov": int(_num(v.get("TO"))), "pf": int(_num(v.get("PF"))), "pm": v.get("+/-", ""),
                })
                # Hollinger game score
                row["gs"] = round(row["pts"] + 0.4 * fgm - 0.7 * fga - 0.4 * (fta - ftm) + 0.7 * row["oreb"]
                                  + 0.3 * row["dreb"] + row["stl"] + 0.7 * row["ast"] + 0.7 * row["blk"]
                                  - 0.4 * row["pf"] - row["tov"], 1)
                tsa = 2 * (fga + 0.44 * fta)
                row["ts"] = round(row["pts"] / tsa, 3) if tsa else None
            out[side].append(row)
    return out


def _flow(d):
    """Score after every scoring play: (elapsed seconds, period, clock, away, home)."""
    pts, last = [], (0, 0)
    for p in d.get("plays", []):
        a, h = int(_num(p.get("awayScore"))), int(_num(p.get("homeScore")))
        per = int(_num((p.get("period") or {}).get("number"), 1))
        clk = (p.get("clock") or {}).get("displayValue", "0")
        if (a, h) != last:
            pts.append((_elapsed(per, clk), per, clk, a, h))
            last = (a, h)
    return pts


# ---------------------------------------------------------------- analysis
def _unfolding(flow, teams, ts):
    home, away = teams["home"], teams["away"]
    out = {"largest": {"home": (0, None), "away": (0, None)}, "ties": 0, "lead_changes": 0, "runs": {}}
    prev_sign, run_team, run_pts, run_start = 0, None, 0, None
    best = {"home": (0, None, None), "away": (0, None, None)}
    la, lh = 0, 0
    for el, per, clk, a, h in flow:
        m = h - a
        if m > out["largest"]["home"][0]:
            out["largest"]["home"] = (m, per)
        if -m > out["largest"]["away"][0]:
            out["largest"]["away"] = (-m, per)
        sign = (m > 0) - (m < 0)
        if sign == 0 and (a or h):
            out["ties"] += 1
        if sign and prev_sign and sign != prev_sign:
            out["lead_changes"] += 1
        if sign:
            prev_sign = sign
        scorer = "home" if h > lh else "away"
        gained = (h - lh) if scorer == "home" else (a - la)
        if scorer == run_team:
            run_pts += gained
        else:
            run_team, run_pts, run_start = scorer, gained, (per, clk)
        if run_pts > best[scorer][0]:
            best[scorer] = (run_pts, run_start, per)
        la, lh = a, h
    out["runs"] = best
    # margin with five minutes left in regulation
    late = [f for f in flow if f[0] <= REG_SECONDS - 300]
    out["late"] = (late[-1][3], late[-1][4]) if late else None
    out["lead_changes"] = max(out["lead_changes"], ts.get("home", {}).get("lead_changes", 0))
    return out


def _four_factors(s, opp):
    fga = s["fga"] or 1
    poss = s["fga"] + 0.44 * s["fta"] - s["oreb"] + s["tov"]
    return {
        "efg": (s["fgm"] + 0.5 * s["tpm"]) / fga,
        "tov_pct": s["tov"] / (s["fga"] + 0.44 * s["fta"] + s["tov"]) if (s["fga"] + s["fta"] + s["tov"]) else 0,
        "orb_pct": s["oreb"] / (s["oreb"] + opp["dreb"]) if (s["oreb"] + opp["dreb"]) else 0,
        "ft_rate": s["ftm"] / fga,
        "poss": poss,
    }


def _why(w, l, ts, players, teams):
    """Rank the edges the winner had, in rough points."""
    sw, sl = ts[w], ts[l]
    fw, fl = _four_factors(sw, sl), _four_factors(sl, sw)
    poss = (fw["poss"] + fl["poss"]) / 2 or 1
    ppp = (teams[w]["score"] + teams[l]["score"]) / 2 / poss
    bench = {side: sum(p.get("pts", 0) for p in players[side] if not p["starter"] and not p["dnp"]) for side in ("home", "away")}
    W, L = teams[w]["name"], teams[l]["name"]
    edges = [
        ("shooting", (fw["efg"] - fl["efg"]) * (sw["fga"] + sl["fga"]) / 2 * 2,
         f"Shot better: {_pct(fw['efg'])} effective field goal percentage to {_pct(fl['efg'])}, "
         f"hitting {sw['fgm']}-of-{sw['fga']} overall and {sw['tpm']}-of-{sw['tpa']} from three "
         f"(the {L}: {sl['fgm']}-of-{sl['fga']}, {sl['tpm']}-of-{sl['tpa']})."),
        ("turnovers", (sl["tov"] - sw["tov"]) * ppp,
         f"Took care of the ball: {_pl(sw['tov'], 'turnover')} to the {_poss(L)} {sl['tov']}."),
        ("rebounding", (sw["oreb"] - sl["oreb"]) * ppp,
         f"Won the offensive glass {sw['oreb']}–{sl['oreb']} (total rebounds {sw['reb']}–{sl['reb']})."),
        ("free throws", sw["ftm"] - sl["ftm"],
         f"Got to the line more: {sw['ftm']}-of-{sw['fta']} free throws to {sl['ftm']}-of-{sl['fta']}."),
        ("threes", (sw["tpm"] - sl["tpm"]) * 3 * 0.5,
         f"Won the three-point battle {sw['tpm']}–{sl['tpm']}, worth {abs(sw['tpm'] - sl['tpm']) * 3} points."),
        ("paint", (sw["paint"] - sl["paint"]) * 0.5,
         f"Owned the paint, outscoring the {L} {sw['paint']}–{sl['paint']} inside."),
        ("transition", (sw["fb"] - sl["fb"]) * 0.6,
         f"Ran: {sw['fb']} fast-break points to {sl['fb']}."),
        ("bench", (bench[w] - bench[l]) * 0.5,
         f"Got more from the bench: {bench[w]} points to {bench[l]}."),
    ]
    short = {
        "shooting": f"shooting ({_pct(fw['efg'])} effective field goal percentage to {_pct(fl['efg'])})",
        "turnovers": f"ball security ({_pl(sw['tov'], 'turnover')} to {sl['tov']})",
        "rebounding": f"the offensive glass ({sw['oreb']}–{sl['oreb']})",
        "free throws": f"the free-throw line ({sw['ftm']}–{sl['ftm']} in makes)",
        "threes": f"the three-point line ({sw['tpm']}–{sl['tpm']} in makes)",
        "paint": f"the paint ({sw['paint']}–{sl['paint']})",
        "transition": f"transition ({sw['fb']}–{sl['fb']} in fast-break points)",
        "bench": f"bench scoring ({bench[w]}–{bench[l]})",
    }
    edges.sort(key=lambda e: e[1], reverse=True)
    won = [e for e in edges if e[1] >= 1.5][:3]
    lost = [e for e in edges if e[1] <= -2]
    counter = None
    if lost:
        k = lost[-1][0]
        counter = {
            "shooting": f"The {L} actually shot better ({_pct(fl['efg'])} eFG to {_pct(fw['efg'])}) and still lost.",
            "turnovers": f"The {W} won despite committing more turnovers ({sw['tov']} to {sl['tov']}).",
            "rebounding": f"The {L} won the offensive glass {sl['oreb']}–{sw['oreb']} but couldn't cash in enough.",
            "free throws": f"The {L} made more free throws ({sl['ftm']} to {sw['ftm']}).",
            "threes": f"The {L} made more threes ({sl['tpm']} to {sw['tpm']}).",
            "paint": f"The {L} won the paint {sl['paint']}–{sw['paint']}.",
            "transition": f"The {L} won in transition, {sl['fb']}–{sw['fb']} on the break.",
            "bench": f"The {_poss(L)} bench outscored the {_poss(W)} {bench[l]}–{bench[w]}.",
        }[k]
    factors = {side: {k: round(v, 3) for k, v in _four_factors(ts[side], ts['away' if side == 'home' else 'home']).items()}
               for side in ("home", "away")}
    return ([{"factor": e[0], "points": round(e[1], 1), "text": e[2], "short": short[e[0]]} for e in won],
            counter, factors, bench)


def _standouts(players, teams):
    rows = [dict(p, side=side, team=teams[side]["name"]) for side in ("home", "away") for p in players[side] if not p["dnp"]]
    rows.sort(key=lambda p: p["gs"], reverse=True)
    out = []
    for p in rows[:4]:
        cats = [c for c in ("pts", "reb", "ast", "stl", "blk") if p[c] >= 10]
        feats = []
        if len(cats) >= 3:
            feats.append("triple-double")
        elif len(cats) == 2:
            feats.append("double-double")
        if p["pts"] >= 40:
            feats.append(f"{p['pts']}-point night")
        if p["tpm"] >= 6:
            feats.append(f"{p['tpm']} threes")
        if p["fga"] >= 12 and p["ts"] and p["ts"] >= 0.70:
            feats.append(f"{_pct(p['ts'])} true shooting")
        if p["blk"] >= 4:
            feats.append(f"{p['blk']} blocks")
        if p["stl"] >= 4:
            feats.append(f"{p['stl']} steals")
        line = (f"{p['pts']} pts ({p['fgm']}-{p['fga']} FG, {p['tpm']}-{p['tpa']} 3PT, {p['ftm']}-{p['fta']} FT), "
                f"{p['reb']} reb, {p['ast']} ast" + (f", {p['stl']} stl" if p["stl"] >= 2 else "")
                + (f", {p['blk']} blk" if p["blk"] >= 2 else "") + f" in {p['min']} min")
        out.append({"name": p["name"], "team": p["team"], "side": p["side"], "line": line,
                    "gs": p["gs"], "feats": feats, "pm": p["pm"]})
    cold = [p for p in rows if p["fga"] >= 14 and p["fgm"] / p["fga"] <= 0.33]
    cold_txt = [f"{p['name']} ({p['team']}) struggled, shooting {p['fgm']}-of-{p['fga']}." for p in cold[:2]]
    return out, cold_txt


def _context(w, l, teams, d):
    st = scores.get_standings()
    by = {t["abbr"]: t for c in st["conferences"] for t in c["teams"]}
    out = []
    for side in (w, l):
        t = teams[side]
        s = by.get(t["abbr"])
        if not s:
            continue
        conf = "East" if s["conf"].startswith("East") else "West"
        streak = s["streak"] or ""
        st_txt = ""
        if len(streak) > 1 and streak[1:].isdigit() and int(streak[1:]) >= 3:
            st_txt = f", on a {streak[1:]}-game {'winning' if streak[0] == 'W' else 'losing'} streak"
        out.append(f"The {t['name']} are now {s['w']}-{s['l']}, {s['seed']}{_suffix(s['seed'])} in the {conf}{st_txt}.")
    series = [x.get("summary") for x in d.get("seasonseries", []) if x.get("summary")]
    if series:
        out.append(f"Season series: {series[0]}.")
    return out


def _suffix(n):
    return "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def _parse_rec(s):
    try:
        a, b = s.split("-")[:2]
        return int(a), int(b)
    except (ValueError, AttributeError):
        return None


def analyze(d):
    teams, status, comp = _teams(d)
    state = status.get("state", "pre")
    if state != "post":
        return {"id": comp.get("id"), "state": state, "ready": False}
    ts = _team_stats(d, teams)
    players = _players(d, teams)
    flow = _flow(d)
    w = "home" if teams["home"]["score"] > teams["away"]["score"] else "away"
    l = "away" if w == "home" else "home"
    W, L = teams[w], teams[l]
    margin = W["score"] - L["score"]
    nq = max(len(W["quarters"]), len(L["quarters"]))
    ots = max(0, nq - 4)
    un = _unfolding(flow, teams, ts)
    why, counter, factors, bench = _why(w, l, ts, players, teams)
    stars, cold = _standouts(players, teams)
    deficit = un["largest"][l][0]

    # win probability: lowest the eventual winner fell to
    wp_low = None
    for x in d.get("winprobability", []):
        hp = _num(x.get("homeWinPercentage"), None)
        if hp is None:
            continue
        p = hp if w == "home" else 1 - hp
        wp_low = p if wp_low is None else min(wp_low, p)

    # pre-game records (the header shows records after this game)
    wr, lr = _parse_rec(W["record"]), _parse_rec(L["record"])
    w_in = (wr[0] - 1, wr[1]) if wr else None
    l_in = (lr[0], lr[1] - 1) if lr else None
    upset = bool(w_in and l_in and sum(w_in) >= 5 and sum(l_in) >= 5
                 and (l_in[0] / sum(l_in)) - (w_in[0] / sum(w_in)) >= 0.15)

    top_w = next((s for s in stars if s["side"] == w), None)
    top_l = next((s for s in stars if s["side"] == l), None)
    star_pts = next((p["pts"] for p in players[w] if top_w and p["name"] == top_w["name"]), 0)

    # ---- headline
    if deficit >= 12:
        headline = f"{W['name']} rally from {deficit} down to beat the {L['name']}"
    elif ots:
        headline = f"{W['name']} outlast the {L['name']} in {'overtime' if ots == 1 else f'{ots}OT'}"
    elif margin >= 20:
        headline = f"{W['name']} rout the {L['name']} by {margin}"
    elif upset:
        headline = f"{W['name']} upset the {L['name']}, {W['score']}–{L['score']}"
    elif margin <= 3:
        headline = f"{W['name']} hold off the {L['name']}, {W['score']}–{L['score']}"
    elif top_w:
        headline = f"{top_w['name']} scores {star_pts} as the {W['name']} beat the {L['name']}"
    else:
        headline = f"{W['name']} beat the {L['name']}, {W['score']}–{L['score']}"

    # ---- summary
    venue = (d.get("gameInfo") or {}).get("venue", {}).get("fullName", "")
    rec_w = f" ({W['record']})" if W["record"] else ""
    rec_l = f" ({L['record']})" if L["record"] else ""
    summary = (f"The {W['name']}{rec_w} beat the {L['name']}{rec_l} {W['score']}–{L['score']}"
               f"{' in ' + ('overtime' if ots == 1 else f'{ots} overtimes') if ots else ''}"
               f"{' at ' + venue if venue else ''}.")
    if upset:
        summary += f" It was an upset: the {W['name']} came in {w_in[0]}-{w_in[1]}, the {L['name']} {l_in[0]}-{l_in[1]}."
    if why:
        summary += f" The deciding edge was {why[0]['short']}."

    # ---- how it unfolded
    unfold = []
    qh, qa = teams["home"]["quarters"], teams["away"]["quarters"]
    if len(qh) >= 2 and len(qa) >= 2:
        hh, ha = sum(qh[:2]), sum(qa[:2])
        leader = "home" if hh > ha else "away" if ha > hh else None
        unfold.append(f"At halftime it was {teams['away']['name']} {ha}, {teams['home']['name']} {hh}"
                      + (f" ({teams[leader]['name']} by {abs(hh - ha)})." if leader else ", tied."))
    if len(qh) >= 4 and len(qa) >= 4:
        diffs = [(i + 1, (qh[i] - qa[i]) if w == "home" else (qa[i] - qh[i])) for i in range(min(len(qh), len(qa)))]
        bq = max(diffs, key=lambda x: x[1])
        if bq[1] >= 5:
            unfold.append(f"The {W['name']} won the {_period_name(bq[0])} by {bq[1]}"
                          f" ({(qa if w == 'away' else qh)[bq[0] - 1]}–{(qh if w == 'away' else qa)[bq[0] - 1]}), "
                          f"their best stretch of the night.")
    for side in (w, l):
        run = un["runs"][side]
        if run[0] >= 9 and run[1]:
            unfold.append(f"The {_poss(teams[side]['name'])} biggest run was {run[0]}-0, starting with "
                          f"{run[1][1]} left in the {_period_name(run[1][0])}.")
    if deficit >= 6:
        unfold.append(f"The {W['name']} trailed by as many as {deficit} before coming back.")
    lw = un["largest"][w][0]
    if lw >= 5:
        unfold.append(f"The {_poss(W['name'])} largest lead was {lw}.")
    if un["lead_changes"] or un["ties"]:
        unfold.append(f"There {'was' if un['lead_changes'] == 1 else 'were'} {_pl(un['lead_changes'], 'lead change')} "
                      f"and {_pl(un['ties'], 'tie')}.")
    if un["late"] and not ots:
        a5, h5 = un["late"]
        m5 = (h5 - a5) if w == "home" else (a5 - h5)
        if m5 < 0:
            unfold.append(f"With five minutes left the {W['name']} were down {-m5} and closed the game "
                          f"{W['score'] - (h5 if w == 'home' else a5)}–{L['score'] - (a5 if w == 'home' else h5)}.")
        elif m5 <= 6:
            unfold.append(f"It was a {m5}-point game with five minutes left; the {W['name']} closed it out.")
        else:
            unfold.append(f"The {W['name']} led by {m5} with five minutes left and were never seriously threatened.")
    if wp_low is not None and wp_low <= 0.2:
        unfold.append(f"At their lowest point, the {W['name']} had only about {round(wp_low * 100)} percent odds to win "
                      f"by ESPN's win-probability model.")

    standouts_txt = []
    if top_w:
        standouts_txt.append(f"{top_w['name']} led the {W['name']}: {top_w['line']}.")
    if top_l:
        standouts_txt.append(f"For the {L['name']}, {top_l['name']} had {top_l['line']}.")

    return {
        "id": comp.get("id"), "state": "post", "ready": True,
        "start": comp.get("date") or "",   # UTC tip-off; the browser shows it in local time
        "headline": headline, "summary": summary,
        "winner": w, "teams": teams, "margin": margin, "overtimes": ots, "upset": upset,
        "venue": venue, "attendance": (d.get("gameInfo") or {}).get("attendance"),
        "unfolding": unfold,
        "why": why, "counter": counter, "factors": factors, "bench": bench,
        "standouts": stars, "standouts_text": standouts_txt, "cold": cold,
        "context": _context(w, l, teams, d),
        "team_stats": ts,
        "box": players,
        "flow": [[round(f[0]), f[3], f[4]] for f in flow],
        "wp_low": round(wp_low, 3) if wp_low is not None else None,
        "links": _links(d),
        "tags": [teams["away"]["abbr"], teams["home"]["abbr"]],
        "updated": _now(),
    }


def _links(d):
    out = []
    art = d.get("article") or {}
    href = ((art.get("links") or {}).get("web") or {}).get("href")
    if href and art.get("headline"):
        out.append({"title": art["headline"], "url": safe_url(href), "source": "ESPN recap"})
    for a in ((d.get("news") or {}).get("articles") or [])[:4]:
        href = ((a.get("links") or {}).get("web") or {}).get("href")
        if href and a.get("headline") and all(x["url"] != href for x in out):
            out.append({"title": a["headline"], "url": safe_url(href), "source": "ESPN"})
    return out


# ---------------------------------------------------------------- public API
def get_game(event_id, force=False):
    if not str(event_id).isdigit():
        raise ValueError("bad game id")

    def build():
        return analyze(json.loads(fetch(SUMMARY.format(event_id), timeout=25)))

    hit = CACHE.get(("game", event_id), FINAL_TTL, build, force)
    if not hit.get("ready") and hit.get("state") != "post":
        # not finished yet: don't keep it for 12 hours
        return CACHE.get(("game-live", event_id), LIVE_TTL, build, True)
    return hit


def get_games(day=None, force=False):
    """Analyses for every finished game on a day (default: the latest day with results)."""
    if day is None:
        today = scores.get_scores()
        d0 = date.fromisoformat(today["date"]) if today.get("date") else date.today()
        for back in (0, 1, 2):
            dd = d0 - timedelta(days=back)
            if any(g["state"] == "post" for g in scores.get_scores(dd.strftime("%Y%m%d"))["games"]):
                day = dd.strftime("%Y%m%d")
                break
        else:
            day = d0.strftime("%Y%m%d")
    sb = scores.get_scores(day)
    done = [g for g in sb["games"] if g["state"] == "post"]
    items, errors = [], []
    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        futs = {ex.submit(get_game, g["id"], force): g for g in done}
        for f in cf.as_completed(futs):
            g = futs[f]
            try:
                a = f.result()
                if a.get("ready"):
                    items.append({k: a[k] for k in ("id", "headline", "summary", "teams", "margin", "overtimes",
                                                    "upset", "tags", "winner")})
            except Exception as e:
                errors.append({"game": f"{g['away']['abbr']} at {g['home']['abbr']}", "error": f"{type(e).__name__}: {e}"[:150]})
    order = {g["id"]: i for i, g in enumerate(done)}
    items.sort(key=lambda x: order.get(x["id"], 99))
    return {"date": sb["date"], "items": items, "errors": errors, "pending": len(sb["games"]) - len(done)}
