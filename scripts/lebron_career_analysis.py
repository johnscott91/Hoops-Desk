"""LeBron James career analysis.

Reads the raw Basketball-Reference tables in data/raw/lebron_james/,
checks them against the page's career rows, merges them into one
season table, and writes:
  data/processed/lebron_james_seasons.csv
  data/processed/lebron_james_summary.json

Standard library only. Run from anywhere:
  python scripts/lebron_career_analysis.py
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw" / "lebron_james"
OUT = ROOT / "data" / "processed"
KAREEM_RECORD = 38387  # previous all-time regular-season points record


def load(name):
    with open(RAW / name, newline="") as f:
        rows = list(csv.DictReader(f))
    career = next(r for r in rows if r["Season"] == "Career")
    seasons = [r for r in rows if r["Season"] != "Career"]
    return seasons, career


def num(v):
    if v in ("", None):
        return None
    return float(v)


pg, pg_career = load("per_game.csv")
tot, tot_career = load("totals.csv")
adv, adv_career = load("advanced.csv")
po, po_career = load("playoffs_per_game.csv")

# ---- integrity checks: season totals must sum to the page's career row
checks = {}
for col in ("G", "MP", "PTS", "TRB", "AST"):
    s = sum(int(r[col]) for r in tot)
    checks[col] = {"sum": s, "career_row": int(tot_career[col]), "ok": s == int(tot_career[col])}
checks["season_count_match"] = len(pg) == len(tot) == len(adv)

# ---- merge
tot_by = {r["Season"]: r for r in tot}
adv_by = {r["Season"]: r for r in adv}
po_by = {r["Season"]: r for r in po}
seasons = []
cum_pts = 0
for r in pg:
    s = r["Season"]
    t, a = tot_by[s], adv_by[s]
    cum_pts += int(t["PTS"])
    row = {
        "season": s,
        "start_year": int(s[:4]),
        "age": int(r["Age"]),
        "team": r["Team"],
        "g": int(r["G"]),
        "mp": num(r["MP"]),
        "pts": num(r["PTS"]),
        "trb": num(r["TRB"]),
        "ast": num(r["AST"]),
        "stl": num(r["STL"]),
        "blk": num(r["BLK"]),
        "tov": num(r["TOV"]),
        "fg_pct": num(r["FG%"]),
        "fg3": num(r["3P"]),
        "fg3a": num(r["3PA"]),
        "fg3_pct": num(r["3P%"]),
        "efg_pct": num(r["eFG%"]),
        "ft_pct": num(r["FT%"]),
        "tot_mp": int(t["MP"]),
        "tot_pts": int(t["PTS"]),
        "tot_trb": int(t["TRB"]),
        "tot_ast": int(t["AST"]),
        "cum_pts": cum_pts,
        "per": num(a["PER"]),
        "ts_pct": num(a["TS%"]),
        "ws": num(a["WS"]),
        "ws48": num(a["WS/48"]),
        "bpm": num(a["BPM"]),
        "vorp": num(a["VORP"]),
        "in_progress": s == "2026-27",
    }
    row["pts36"] = round(row["tot_pts"] / row["tot_mp"] * 36, 1)
    row["ast36"] = round(row["tot_ast"] / row["tot_mp"] * 36, 1)
    row["trb36"] = round(row["tot_trb"] / row["tot_mp"] * 36, 1)
    p = po_by.get(s)
    row["po_g"] = int(p["G"]) if p else 0
    row["po_pts"] = num(p["PTS"]) if p else None
    seasons.append(row)

complete = [r for r in seasons if not r["in_progress"]]


def best(key, rows=complete):
    r = max(rows, key=lambda x: x[key])
    return {"season": r["season"], "value": r[key], "age": r["age"]}


# ---- team stints (weighted by totals, not averages of averages)
stints = [
    ("Cleveland (1st)", "2003-04", "2009-10"),
    ("Miami", "2010-11", "2013-14"),
    ("Cleveland (2nd)", "2014-15", "2017-18"),
    ("LA Lakers", "2018-19", "2025-26"),
    ("Philadelphia", "2026-27", "2026-27"),
]
stint_out = []
for name, a, b in stints:
    rs = [r for r in seasons if a[:4] <= r["season"][:4] <= b[:4]]
    g = sum(r["g"] for r in rs)
    stint_out.append({
        "stint": name,
        "seasons": f"{a}–{b}" if a != b else a,
        "n_seasons": len(rs),
        "g": g,
        "ppg": round(sum(r["tot_pts"] for r in rs) / g, 1),
        "rpg": round(sum(r["tot_trb"] for r in rs) / g, 1),
        "apg": round(sum(r["tot_ast"] for r in rs) / g, 1),
        "ws": round(sum(r["ws"] for r in rs), 1),
        "avg_per": round(sum(r["per"] * r["tot_mp"] for r in rs) / sum(r["tot_mp"] for r in rs), 1),
        "po_g": sum(r["po_g"] for r in rs),
    })

# ---- age bands
bands = [("19–24", 19, 24), ("25–29", 25, 29), ("30–34", 30, 34), ("35–39", 35, 39), ("40+", 40, 99)]
band_out = []
for label, lo, hi in bands:
    rs = [r for r in seasons if lo <= r["age"] <= hi]
    g = sum(r["g"] for r in rs)
    mp = sum(r["tot_mp"] for r in rs)
    band_out.append({
        "band": label,
        "g_per_season": round(g / len(rs), 1),
        "ppg": round(sum(r["tot_pts"] for r in rs) / g, 1),
        "apg": round(sum(r["tot_ast"] for r in rs) / g, 1),
        "mpg": round(mp / g, 1),
        "per": round(sum(r["per"] * r["tot_mp"] for r in rs) / mp, 1),
        "ws48": round(sum(r["ws"] for r in rs) / mp * 48, 3),
    })

# ---- milestones
record_season = next(r for r in seasons if r["cum_pts"] > KAREEM_RECORD)
k40 = next(r for r in seasons if r["cum_pts"] >= 40000)

# ---- three-point evolution
early = [r for r in seasons if r["start_year"] <= 2009]
late = [r for r in seasons if 2018 <= r["start_year"] <= 2024]

summary = {
    "checks": checks,
    "career": {
        "seasons": len(seasons),
        "g": int(tot_career["G"]),
        "pts": int(tot_career["PTS"]),
        "trb": int(tot_career["TRB"]),
        "ast": int(tot_career["AST"]),
        "ppg": float(pg_career["PTS"]),
        "rpg": float(pg_career["TRB"]),
        "apg": float(pg_career["AST"]),
        "per": float(adv_career["PER"]),
        "ts_pct": float(adv_career["TS%"]),
        "ws": float(adv_career["WS"]),
        "vorp": float(adv_career["VORP"]),
        "po_g": int(po_career["G"]),
        "po_ppg": float(po_career["PTS"]),
        "po_rpg": float(po_career["TRB"]),
        "po_apg": float(po_career["AST"]),
    },
    "peaks": {k: best(k) for k in ("pts", "per", "ws", "bpm", "vorp", "ts_pct", "ast")},
    "seasons_25ppg": sum(1 for r in complete if r["pts"] >= 25),
    "seasons_25ppg_age35plus": [r["season"] for r in complete if r["pts"] >= 25 and r["age"] >= 35],
    "record_broken_in": record_season["season"],
    "passed_40k_in": k40["season"],
    "threes": {
        "fg3a_2003_2010": round(sum(r["fg3a"] * r["g"] for r in early) / sum(r["g"] for r in early), 1),
        "fg3a_2018_2025": round(sum(r["fg3a"] * r["g"] for r in late) / sum(r["g"] for r in late), 1),
        "peak_fg3a": best("fg3a", seasons),
    },
    "games_missed": {
        "first_15_avg_g": round(sum(r["g"] for r in seasons[:15]) / 15, 1),
        "lal_avg_g": round(sum(r["g"] for r in seasons if r["team"] == "LAL") / 8, 1),
    },
    "stints": stint_out,
    "age_bands": band_out,
}

OUT.mkdir(parents=True, exist_ok=True)
with open(OUT / "lebron_james_seasons.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(seasons[0].keys()))
    w.writeheader()
    w.writerows(seasons)
with open(OUT / "lebron_james_summary.json", "w") as f:
    json.dump(summary, f, indent=2)

print(json.dumps(summary, indent=2))
