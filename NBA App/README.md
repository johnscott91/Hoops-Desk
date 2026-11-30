# Hoops Desk

A local NBA app: live scores, standings, news, longer articles, podcast episodes you can play
in the page, and the analysis reports from this NBA folder, all in one place.

## Run it

Double-click **Start Hoops Desk.bat**. It starts the app and opens http://localhost:8000
in your browser. Close the black window to stop it.

Or from a terminal in this folder:

```
python server.py                      # this PC only; opens the browser
python server.py --lan                # this PC + phones on the same Wi-Fi
python server.py --port 8080 --no-open
```

It needs only Python 3 (no installs) and an internet connection for the feeds.

## Use it on your phone

1. Start the app with **Start Hoops Desk.bat**. The first time, Windows Firewall asks whether
   Python may accept connections: allow it on **Private networks** (your home Wi-Fi) only.
2. On the PC, the Today page shows an **On your phone** box with a QR code and an address like
   `http://192.168.1.20:8000`. The black window prints the same address.
3. With the phone on the same Wi-Fi, scan the code with the camera (or type the address).
4. Install it: on iPhone, Safari → Share → **Add to Home Screen**; on Android, Chrome → ⋮ →
   **Add to Home screen**. It opens full screen with its own basketball icon.

The phone only works while the PC is on and the app is running, and only on the same Wi-Fi.
Using it anywhere would mean hosting it online (a free tier on a host such as Render works for an
app like this); that needs an account you create.

## What's in it

| Tab       | What it shows                                                    |
|-----------|------------------------------------------------------------------|
| Today     | Score strip, top headline, latest news, new episodes, long reads, your analysis |
| Scores    | Every game for a day (‹ › to change days); live games refresh every 30 seconds |
| Standings | East and West, with the playoff (top 6) and play-in (7–10) lines |
| News      | ESPN, CBS Sports, Yahoo Sports                                   |
| Articles  | SB Nation, The Guardian, New York Times                          |
| Podcasts  | 7 NBA shows; press Play to listen in the bar at the bottom       |
| Analysis  | The **Daily Brief**, an in-depth **analysis of every finished game**, then every `.html` report in `../Analysis` |

## Analysis that writes itself

- **Daily Brief** (`briefs.py`, `/api/brief`): Hoops Desk analyzes the latest scores and standings
  on its own: upsets, thrillers and blowouts, winning and losing streaks, team of the week, the
  races for the top seed, 6th place and the last play-in spot, and teams whose record doesn't
  match their scoring margin. Each finding is scored, so the most important one leads. It's
  rebuilt every 15 minutes and works anywhere the app runs, including Render.
- **Game analysis** (`games.py`, `/api/games`, `/api/game?id=`): every finished game gets its own
  in-depth page, built from ESPN's box score and play-by-play: a headline and summary, how it
  unfolded (halftime, best quarter, biggest runs, largest leads and deficits, lead changes and
  ties, the last five minutes, win-probability low point), why the winner won (four factors plus
  threes, paint, transition and bench, ranked by their worth in points, and the stat the loser
  won), standouts (Hollinger game score, double-doubles and other feats), what it means
  (records, standings, streaks, season series), a lead-tracker chart, quarter scores, team stats
  and full box scores. Open one from **Game analysis** on any final in Scores, a final chip on
  Today, or the list in the Analysis tab.
- **Morning report** (written by Claude): a scheduled Claude task runs each morning, reads
  `python ../scripts/daily_context.py`, picks the 3–4 biggest storylines, checks them against the
  sources, writes a full report into `../Analysis/`, and pushes it to GitHub (so Render publishes
  it). The rules it follows are in `../scripts/DAILY_REPORT.md`; the look comes from
  `../scripts/templates/daily_report_template.html`. It runs while the Claude app is open on this
  PC; if the PC is off at report time, it runs the next time the app opens.

Search and the team menu filter every tab. Click a team tag on any story to filter by that team.
Feeds are cached for 10 minutes (podcasts 30); **Refresh** fetches them again right away.

## Add or remove sources

Edit `sources.json`; changes apply on the next Refresh, no restart needed.

- News or article feed: add `{"name": "...", "url": "<RSS or Atom URL>", "kind": "news"}`
  (or `"kind": "articles"`).
- Podcast: add `{"name": "...", "url": "<podcast RSS URL>"}`. To find a show's feed URL, search
  it on Apple Podcasts' lookup: `https://itunes.apple.com/search?media=podcast&term=<show name>`
  and copy `feedUrl`.
- Reports folder: `analysis_dirs` lists folders (relative to this one) whose reports appear
  under Analysis.

If a source can't be reached, the app says so under that list and shows everything else.

## Files

```
server.py      web server and API (/api/scores, /api/standings, /api/news, /api/articles,
               /api/podcasts, /api/analysis, /api/teams, /api/info)
scores.py      scores and standings from ESPN's public scoreboard and standings data
briefs.py      the Daily Brief: ranked findings computed from scores and standings
games.py       per-game analysis from each game's box score and play-by-play
feeds.py       fetches, parses (RSS + Atom), cleans, de-duplicates and caches the feeds
teams.py       the 30 teams and the words used to tag stories with them
sources.json   the feed list
static/        the app itself (index.html, app.css, app.js, manifest + icons for home-screen install)
tools/         make_icons.py redraws the app icons
tests/         python -m unittest discover tests -v   (uses the live feeds)
```
