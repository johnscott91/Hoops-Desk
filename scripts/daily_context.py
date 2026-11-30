"""Print everything the morning report needs, as one Markdown digest.

python scripts/daily_context.py            # prints to the screen
python scripts/daily_context.py out.md     # also saves to a file

Uses the Hoops Desk app's own modules, so it sees exactly what the app shows:
last night's results, the Daily Brief's ranked findings, standings, headlines,
new podcast episodes, and which reports already exist.
"""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

NBA = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(NBA / "NBA App"))

import briefs  # noqa: E402
import feeds  # noqa: E402
import scores  # noqa: E402


def recent(iso, hours):
    if not iso:
        return False
    t = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return datetime.now(timezone.utc) - t <= timedelta(hours=hours)


def main():
    out = []
    w = out.append
    b = briefs.get_brief()
    st = scores.get_standings()

    w(f"# NBA daily context, {b['date']}\n")
    w(f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} local time from ESPN scores/standings and the app's news feeds.\n")

    w(f"## Results ({b['results_date']})\n")
    for r in b["results"]:
        w(f"- {r['w_name']} beat {r['l_name']} {r['score']}{' (OT)' if r['ot'] else ''} — {r['link']}")
    w("")

    w("## Daily Brief findings (ranked by importance score)\n")
    for f in b["findings"][:15]:
        w(f"- [{f['score']}] **{f['title']}** ({f['section']}): {f['text']}")
    w("")

    w("## Standings\n")
    for c in st["conferences"]:
        w(f"### {c['name']}")
        w("| # | Team | W-L | GB | L10 | Strk | PF | PA |")
        w("|---|---|---|---|---|---|---|---|")
        for t in c["teams"]:
            w(f"| {t['seed']} | {t['short']} | {t['w']}-{t['l']} | {t['gb']} | {t['l10']} | {t['streak']} | "
              f"{t['pf'] or ''} | {t['pa'] or ''} |")
        w("")

    w("## Last 7 days (record, average margin)\n")
    for r in b["week"]:
        w(f"- {r['name']}: {r['w']}-{r['l']}, {r['margin']:+}")
    w("")

    for kind, label in (("news", "Headlines (last 36 hours)"), ("articles", "Articles (last 4 days)")):
        hours = 36 if kind == "news" else 96
        items = [i for i in feeds.get_items(kind)["items"] if recent(i["published"], hours)]
        w(f"## {label}\n")
        for i in items[:40]:
            w(f"- **{i['title']}** ({i['source']}, {i['published']}) {i['link']}")
            if i["summary"]:
                w(f"  {i['summary']}")
        w("")

    eps = [e for e in feeds.get_podcasts()["items"] if recent(e["published"], 48)]
    w("## New podcast episodes (last 48 hours)\n")
    for e in eps:
        w(f"- **{e['show']}**: {e['title']} ({e['published']})")
        if e["summary"]:
            w(f"  {e['summary']}")
    w("")

    w("## Reports already published (avoid repeating these angles)\n")
    for r in feeds.get_analysis()["items"][:15]:
        w(f"- {r['date']}: {r['title']} — {r['headline']}")
    w("")

    text = "\n".join(out)
    if len(sys.argv) > 1:
        Path(sys.argv[1]).write_text(text, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
