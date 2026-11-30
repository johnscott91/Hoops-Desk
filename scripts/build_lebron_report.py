"""Build the LeBron James HTML report from the processed data.

Run lebron_career_analysis.py first, then:
  python scripts/build_lebron_report.py
Writes: Analysis/2026-11-30 LeBron James Career Stats Analysis.html (inside the NBA folder)
"""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROC = ROOT / "data" / "processed"
TEMPLATE = ROOT / "scripts" / "templates" / "lebron_report_template.html"
OUT = ROOT / "Analysis" /"2026-11-30 LeBron James Career Stats Analysis.html"

rows = []
with open(PROC / "lebron_james_seasons.csv", newline="") as f:
    for r in csv.DictReader(f):
        rows.append({
            "season": r["season"], "sy": int(r["start_year"]), "age": int(r["age"]),
            "team": r["team"], "g": int(r["g"]), "mp": float(r["mp"]),
            "pts": float(r["pts"]), "trb": float(r["trb"]), "ast": float(r["ast"]),
            "fg3a": float(r["fg3a"]), "ts": float(r["ts_pct"]), "per": float(r["per"]),
            "ws": float(r["ws"]), "bpm": float(r["bpm"]), "cum": int(r["cum_pts"]),
            "po_g": int(r["po_g"]), "ip": r["in_progress"] == "True",
        })
summary = json.loads((PROC / "lebron_james_summary.json").read_text())

html = TEMPLATE.read_text(encoding="utf-8")
html = html.replace("__DATA__", json.dumps(rows, separators=(",", ":")))
html = html.replace("__SUMMARY__", json.dumps(summary, separators=(",", ":")))
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(html, encoding="utf-8")
print(f"wrote {OUT} ({len(html):,} bytes)")
