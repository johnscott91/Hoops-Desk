"""End-to-end checks: start the server on a spare port and hit every route.

Run from the NBA App folder:  python -m unittest discover tests -v
The feed tests use the live internet.
"""
import datetime
import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import feeds  # noqa: E402
import server  # noqa: E402
from teams import tag_teams  # noqa: E402


class AppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = server.make_server(0)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=90) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()

    def get_json(self, path):
        return json.loads(self.get(path)[2])

    def status(self, path):
        try:
            return self.get(path)[0]
        except urllib.error.HTTPError as e:
            return e.code

    # ---- static files
    def test_static(self):
        for path, ctype in [("/", "text/html"), ("/app.js", "text/javascript"), ("/app.css", "text/css")]:
            code, ct, body = self.get(path)
            self.assertEqual(code, 200)
            self.assertTrue(ct.startswith(ctype), (path, ct))
            self.assertGreater(len(body), 500)

    def test_no_path_traversal(self):
        for p in ["/../server.py", "/..%2Fserver.py", "/%2e%2e/sources.json",
                  "/reports/0/..%2F..%2Fserver.py", "/reports/9/x.html", "/reports/0/nope.html"]:
            self.assertEqual(self.status(p), 404, p)

    # ---- feeds
    def check_items(self, data, keys):
        self.assertIn("items", data)
        self.assertGreater(len(data["items"]), 0, f"no items; errors={data.get('errors')}")
        for it in data["items"]:
            for k in keys:
                self.assertIn(k, it)
            for k in ("link", "image", "audio"):
                if it.get(k):
                    self.assertTrue(it[k].startswith(("http://", "https://")), it[k])
        dates = [i["published"] for i in data["items"] if i["published"]]
        self.assertEqual(dates, sorted(dates, reverse=True), "not newest first")

    def test_news(self):
        d = self.get_json("/api/news")
        self.check_items(d, ["id", "title", "link", "source", "published", "teams"])
        print(f"\n  news: {len(d['items'])} items, errors: {d['errors']}")

    def test_articles(self):
        d = self.get_json("/api/articles")
        self.check_items(d, ["id", "title", "link", "source"])
        print(f"\n  articles: {len(d['items'])} items, errors: {d['errors']}")

    def test_podcasts(self):
        d = self.get_json("/api/podcasts")
        self.check_items(d, ["id", "title", "show", "audio", "duration"])
        shows = sorted({e["show"] for e in d["items"]})
        print(f"\n  podcasts: {len(d['items'])} episodes from {len(shows)} shows, errors: {d['errors']}")

    def test_analysis_and_report(self):
        d = self.get_json("/api/analysis")
        titles = [r["title"] for r in d["items"]]
        self.assertIn("LeBron James Career", titles)
        r = next(r for r in d["items"] if r["title"] == "LeBron James Career")
        self.assertTrue(r["headline"])
        self.assertIsInstance(r["teams"], list)
        code, ct, body = self.get(r["url"])
        self.assertEqual(code, 200)
        self.assertTrue(ct.startswith("text/html"))
        self.assertIn(b"LeBron James", body)

    def test_teams(self):
        self.assertEqual(len(self.get_json("/api/teams")), 30)

    # ---- scores + standings
    def test_scores(self):
        known = {t["abbr"] for t in self.get_json("/api/teams")}
        d = self.get_json("/api/scores")
        self.assertTrue(d["date"])
        for g in d["games"]:
            self.assertIn(g["state"], ("pre", "in", "post"))
            self.assertIn(g["home"]["abbr"], known)
            self.assertIn(g["away"]["abbr"], known)
        # the day before ESPN's current day should have a full slate on record
        prev = (datetime.date.fromisoformat(d["date"]) - datetime.timedelta(days=1)).strftime("%Y%m%d")
        d2 = self.get_json(f"/api/scores?date={prev}")
        self.assertEqual(d2["date"].replace("-", ""), prev)
        print(f"\n  scores: {len(d['games'])} games on {d['date']}, {len(d2['games'])} on {d2['date']}")
        self.assertEqual(self.status("/api/scores?date=bad"), 400)

    def test_standings(self):
        known = {t["abbr"] for t in self.get_json("/api/teams")}
        d = self.get_json("/api/standings")
        self.assertEqual(len(d["conferences"]), 2)
        teams = [t for c in d["conferences"] for t in c["teams"]]
        self.assertEqual({t["abbr"] for t in teams}, known)
        for c in d["conferences"]:
            self.assertEqual([t["seed"] for t in c["teams"]], list(range(1, 16)))

    def test_brief(self):
        known = {t["abbr"] for t in self.get_json("/api/teams")}
        d = self.get_json("/api/brief")
        self.assertTrue(d["headline"])
        self.assertLessEqual(len(d["top"]), 5)
        scores_ = [f["score"] for f in d["findings"]]
        self.assertEqual(scores_, sorted(scores_, reverse=True), "findings not ranked")
        for f in d["findings"]:
            self.assertTrue(f["title"] and f["text"])
            self.assertTrue(set(f["teams"]) <= known, f)
        self.assertEqual(d["top"], d["findings"][:5])
        print(f"\n  brief: {len(d['findings'])} findings; lead: {d['headline']}")

    def test_game_analysis(self):
        L = self.get_json("/api/games")
        self.assertGreater(len(L["items"]), 0, f"no analyses; errors={L['errors']}")
        self.assertEqual(L["errors"], [])
        for item in L["items"]:
            g = self.get_json(f"/api/game?id={item['id']}")
            self.assertTrue(g["ready"])
            w, l = g["teams"][g["winner"]], g["teams"]["away" if g["winner"] == "home" else "home"]
            self.assertGreater(w["score"], l["score"])
            self.assertEqual(sum(w["quarters"]), w["score"], "quarters don't add up")
            self.assertTrue(g["headline"] and g["summary"] and g["unfolding"] and g["standouts"])
            # every player's points add up to the team score
            self.assertEqual(sum(p.get("pts", 0) for p in g["box"][g["winner"]]), w["score"])
            # the lead tracker ends at the final score
            self.assertEqual(g["flow"][-1][1:], [g["teams"]["away"]["score"], g["teams"]["home"]["score"]])
            for text in [g["headline"], g["summary"], *g["unfolding"]]:
                self.assertNotIn("' ", text.replace("s' ", ""), f"bad possessive: {text}")
        print(f"\n  game analysis: {len(L['items'])} games on {L['date']} checked")
        self.assertEqual(self.status("/api/game?id=abc"), 400)
        self.assertEqual(self.status("/api/games?date=bad"), 400)

    def test_install_files(self):
        code, ct, body = self.get("/manifest.webmanifest")
        self.assertEqual(json.loads(body)["display"], "standalone")
        self.assertTrue(ct.startswith("application/manifest+json"))
        for size in (180, 192, 512):
            code, ct, body = self.get(f"/icon-{size}.png")
            self.assertEqual(ct, "image/png")
            self.assertTrue(body.startswith(b"\x89PNG"))
        self.assertIn("phone_url", self.get_json("/api/info"))


class UnitTest(unittest.TestCase):
    def test_tagging(self):
        self.assertEqual(tag_teams("Lakers beat the Celtics"), ["BOS", "LAL"])
        self.assertEqual(tag_teams("the heat index is high"), [])
        self.assertIn("PHI", tag_teams("Sixers rally late"))

    def test_brief_helpers(self):
        import briefs
        self.assertEqual(briefs._ordinal(1), "1st")
        self.assertEqual(briefs._ordinal(11), "11th")
        self.assertEqual(briefs._ordinal(22), "22nd")
        self.assertEqual(briefs._gap({"w": 14, "l": 6}, {"w": 12, "l": 7}), 1.5)
        self.assertEqual(briefs._parse_rec("12-7"), (12, 7))
        self.assertIsNone(briefs._parse_rec(""))

    def test_duration(self):
        self.assertEqual(feeds.fmt_duration("3725"), "1 hr 2 min")
        self.assertEqual(feeds.fmt_duration("45:10"), "45 min")
        self.assertEqual(feeds.fmt_duration("1:00:00"), "1 hr")
        self.assertEqual(feeds.fmt_duration("junk"), "")

    def test_clean_and_urls(self):
        self.assertEqual(feeds.clean("<p>Hi &amp; <b>bye</b></p>"), "Hi & bye")
        self.assertEqual(feeds.safe_url("javascript:alert(1)"), "")
        self.assertEqual(feeds.safe_url(" https://x.com/a "), "https://x.com/a")


if __name__ == "__main__":
    unittest.main(verbosity=2)
