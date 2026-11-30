"""Hoops Desk: a local NBA news, articles and podcast app.

Run:  python server.py            (opens http://localhost:8000, this PC only)
      python server.py --lan      (also reachable from phones on the same Wi-Fi)
      python server.py --port 8080 --no-open
"""
import argparse
import json
import os
import socket
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import briefs
import feeds
import games
import scores
from teams import team_list

APP_DIR = Path(__file__).resolve().parent
STATIC = APP_DIR / "static"
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".webmanifest": "application/manifest+json",
}
INFO = {"phone_url": None, "hosted": False}   # filled in by main()


class Handler(BaseHTTPRequestHandler):
    server_version = "HoopsDesk/0.1"

    def log_message(self, fmt, *args):  # keep the console quiet except for errors
        if args and str(args[1])[:1] in "45":
            sys.stderr.write("%s %s\n" % (self.address_string(), fmt % args))

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8")

    def _not_found(self):
        self._send(404, b"Not found", "text/plain; charset=utf-8")

    def do_GET(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)
        force = query.get("refresh", ["0"])[0] == "1"
        path = url.path
        try:
            if path == "/api/scores":
                try:
                    return self._json(scores.get_scores(query.get("date", [None])[0], force))
                except ValueError as e:
                    return self._json({"error": str(e)}, 400)
            if path == "/api/standings":
                return self._json(scores.get_standings(force))
            if path == "/api/brief":
                return self._json(briefs.get_brief(force))
            if path == "/api/games":
                day = query.get("date", [None])[0]
                if day is not None and not (len(day) == 8 and day.isdigit()):
                    return self._json({"error": "date must be YYYYMMDD"}, 400)
                return self._json(games.get_games(day, force))
            if path == "/api/game":
                try:
                    return self._json(games.get_game(query.get("id", [""])[0], force))
                except ValueError as e:
                    return self._json({"error": str(e)}, 400)
            if path == "/api/info":
                return self._json(INFO)
            if path == "/api/news":
                return self._json(feeds.get_items("news", force))
            if path == "/api/articles":
                return self._json(feeds.get_items("articles", force))
            if path == "/api/podcasts":
                return self._json(feeds.get_podcasts(force))
            if path == "/api/analysis":
                return self._json(feeds.get_analysis())
            if path == "/api/teams":
                return self._json(team_list())
            if path.startswith("/reports/"):
                return self._report(path)
            return self._static(path)
        except Exception as e:
            self._json({"error": f"{type(e).__name__}: {e}"}, 500)

    def _static(self, path):
        if path == "/":
            path = "/index.html"
        f = (STATIC / unquote(path).lstrip("/")).resolve()
        if STATIC not in f.parents or not f.is_file():
            return self._not_found()
        self._send(200, f.read_bytes(), TYPES.get(f.suffix.lower(), "application/octet-stream"))

    def _report(self, path):
        # /reports/<folder index>/<file name>.html ; only files directly inside a listed folder
        parts = path.split("/")
        if len(parts) != 4 or not parts[2].isdigit():
            return self._not_found()
        dirs = feeds.analysis_dirs()
        i, name = int(parts[2]), unquote(parts[3])
        if i >= len(dirs) or "/" in name or "\\" in name or not name.lower().endswith(".html"):
            return self._not_found()
        f = (dirs[i] / name).resolve()
        if f.parent != dirs[i] or not f.is_file():
            return self._not_found()
        self._send(200, f.read_bytes(), TYPES[".html"])


def lan_ip():
    """This PC's address on the local network (no traffic is sent)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return None


def warm_cache():
    for fn in (lambda: feeds.get_items("news"), lambda: feeds.get_items("articles"), feeds.get_podcasts,
               scores.get_scores, scores.get_standings, briefs.get_brief, games.get_games):
        try:
            fn()
        except Exception as e:
            sys.stderr.write(f"warm-up failed: {e}\n")


def make_server(port, lan=False):
    return ThreadingHTTPServer(("0.0.0.0" if lan else "127.0.0.1", port), Handler)


def main():
    # On a host such as Render, PORT is set for us and the app must listen on all interfaces.
    hosted = bool(os.environ.get("PORT"))
    ap = argparse.ArgumentParser(description="Hoops Desk NBA app")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    ap.add_argument("--lan", action="store_true", help="let phones on the same Wi-Fi open the app")
    ap.add_argument("--no-open", action="store_true", help="don't open a browser tab")
    args = ap.parse_args()

    srv = make_server(args.port, args.lan or hosted)
    url = f"http://localhost:{args.port}"
    print(f"Hoops Desk is running at {url}  (press Ctrl+C or close this window to stop)", flush=True)
    if hosted:
        INFO["hosted"] = True
        INFO["phone_url"] = os.environ.get("RENDER_EXTERNAL_URL") or None
        args.no_open = True
    elif args.lan:
        ip = lan_ip()
        if ip:
            INFO["phone_url"] = f"http://{ip}:{args.port}"
            print(f"On your phone (same Wi-Fi), open: {INFO['phone_url']}")
        else:
            print("Couldn't find this PC's Wi-Fi address; phones may not be able to connect.")
    threading.Thread(target=warm_cache, daemon=True).start()
    if not args.no_open:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
