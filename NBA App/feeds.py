"""Fetch, parse and cache the app's news, article and podcast feeds.

Sources live in sources.json and are re-read on every refresh, so you can
add or remove feeds without restarting the server.
"""
import concurrent.futures as cf
import hashlib
import html
import json
import re
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from teams import tag_teams

APP_DIR = Path(__file__).resolve().parent
SOURCES = APP_DIR / "sources.json"
UA = "Mozilla/5.0 (compatible; HoopsDesk/0.1; personal feed reader)"
NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "media": "http://search.yahoo.com/mrss/",
    "itunes": "http://www.itunes.com/dtds/podcast-1.0.dtd",
    "content": "http://purl.org/rss/1.0/modules/content/",
    "dc": "http://purl.org/dc/elements/1.1/",
}
NEWS_TTL = 10 * 60      # seconds
PODCAST_TTL = 30 * 60
MIN_REFRESH = 60        # a forced Refresh can't refetch anything newer than this (protects the sources)

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_IMG = re.compile(r"""<img[^>]+src=["']([^"']+)""", re.I)
_IMG_EXT = re.compile(r"\.(jpe?g|png|webp|gif)(\?|$)", re.I)


# ---------------------------------------------------------------- helpers
def load_sources():
    return json.loads(SOURCES.read_text(encoding="utf-8"))


def fetch(url, timeout=15):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def clean(s, limit=None):
    """HTML fragment -> plain text, optionally cut at a word boundary."""
    if not s:
        return ""
    t = _WS.sub(" ", html.unescape(_TAG.sub(" ", s))).strip()
    if limit and len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0].rstrip(",.;:") + "…"
    return t


def safe_url(u):
    u = (u or "").strip()
    return u if u.startswith(("https://", "http://")) else ""


def parse_date(s):
    if not s:
        return None
    s = s.strip()
    try:
        d = parsedate_to_datetime(s)
    except (TypeError, ValueError, IndexError):
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)


def iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ") if d else None


def uid(*parts):
    return hashlib.sha1("|".join(p or "" for p in parts).encode()).hexdigest()[:12]


def find_image(el, raw_desc):
    for tag in (".//media:content", ".//media:thumbnail"):
        for m in el.findall(tag, NS):
            u = m.get("url")
            if u and (tag.endswith("thumbnail") or m.get("medium") == "image"
                      or (m.get("type") or "").startswith("image") or _IMG_EXT.search(u)):
                return u
    enc = el.find("enclosure")
    if enc is not None and (enc.get("type") or "").startswith("image"):
        return enc.get("url")
    m = _IMG.search(raw_desc or "")
    return m.group(1) if m else None


def fmt_duration(s):
    """'3725', '1:02:05' or '45:10' -> '1 hr 2 min' / '45 min'."""
    if not s:
        return ""
    s = s.strip()
    try:
        if ":" in s:
            secs = 0
            for part in s.split(":"):
                secs = secs * 60 + int(float(part))
        else:
            secs = int(float(s))
    except ValueError:
        return ""
    h, m = divmod(round(secs / 60), 60)
    if h:
        return f"{h} hr {m} min" if m else f"{h} hr"
    return f"{max(m, 1)} min"


# ---------------------------------------------------------------- parsers
def _item(title, link, desc_raw, date, image, source):
    title = clean(title)
    summary = clean(desc_raw, 300)
    if summary == title:
        summary = ""
    return {
        "id": uid(link, title),
        "title": title,
        "link": safe_url(link),
        "summary": summary,
        "published": iso(date),
        "image": safe_url(image),
        "source": source["name"],
        "kind": source.get("kind", "news"),
        "teams": tag_teams(f"{title} {summary}"),
    }


def parse_articles(xml_bytes, source, limit=40):
    """Parse an RSS 2.0 or Atom feed into article dicts."""
    root = ET.fromstring(xml_bytes)
    out = []
    items = root.findall("./channel/item") or root.findall(".//item")
    if items:
        for it in items[:limit]:
            desc = it.findtext("description") or it.findtext("content:encoded", namespaces=NS) or ""
            date = parse_date(it.findtext("pubDate") or it.findtext("dc:date", namespaces=NS))
            out.append(_item(it.findtext("title"), it.findtext("link"), desc, date,
                             find_image(it, desc), source))
    else:
        for e in root.findall("atom:entry", NS)[:limit]:
            link = ""
            for ln in e.findall("atom:link", NS):
                if ln.get("rel") in (None, "alternate"):
                    link = ln.get("href", "")
                    break
            desc = e.findtext("atom:summary", namespaces=NS) or e.findtext("atom:content", namespaces=NS) or ""
            date = parse_date(e.findtext("atom:published", namespaces=NS)
                              or e.findtext("atom:updated", namespaces=NS))
            out.append(_item(e.findtext("atom:title", namespaces=NS), link, desc, date,
                             find_image(e, desc), source))
    return [i for i in out if i["title"] and i["link"]]


def parse_podcast(xml_bytes, show, limit=12):
    root = ET.fromstring(xml_bytes)
    ch = root.find("channel")
    if ch is None:
        return []
    art_el = ch.find("itunes:image", NS)
    art = art_el.get("href") if art_el is not None else ch.findtext("image/url")
    eps = []
    for it in ch.findall("item")[:limit]:
        enc = it.find("enclosure")
        audio = safe_url(enc.get("url")) if enc is not None else ""
        if not audio:
            continue
        title = clean(it.findtext("title"))
        desc = it.findtext("description") or it.findtext("itunes:summary", namespaces=NS) or ""
        summary = clean(desc, 260)
        img_el = it.find("itunes:image", NS)
        eps.append({
            "id": uid(audio, title),
            "title": title,
            "show": show["name"],
            "audio": audio,
            "link": safe_url(it.findtext("link")),
            "published": iso(parse_date(it.findtext("pubDate"))),
            "duration": fmt_duration(it.findtext("itunes:duration", namespaces=NS)),
            "summary": summary,
            "image": safe_url(img_el.get("href") if img_el is not None else art),
            "teams": tag_teams(f"{title} {summary}"),
        })
    return eps


# ---------------------------------------------------------------- cache + gather
class _Cache:
    def __init__(self):
        self._d = {}
        self._lock = threading.Lock()

    def get(self, key, ttl, build, force=False):
        with self._lock:
            hit = self._d.get(key)
            if hit:
                age = time.time() - hit[0]
                if age < min(ttl, MIN_REFRESH) or (not force and age < ttl):
                    return hit[1]
        val = build()
        with self._lock:
            self._d[key] = (time.time(), val)
        return val


CACHE = _Cache()


def _gather(sources, parser):
    items, errors = [], []
    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(lambda s=s: parser(fetch(s["url"]), s)): s for s in sources}
        for f in cf.as_completed(futs):
            s = futs[f]
            try:
                items.extend(f.result())
            except Exception as e:  # one bad feed shouldn't sink the page
                errors.append({"source": s["name"], "error": f"{type(e).__name__}: {e}"[:160]})
    return items, errors


def _dedupe(items):
    seen, out = set(), []
    for i in items:
        key = (i.get("link") or i.get("audio"), i["title"].lower())
        if key[0] in seen or key[1] in seen:
            continue
        seen.update(key)
        out.append(i)
    return out


def _sorted(items):
    return sorted(items, key=lambda i: i["published"] or "", reverse=True)


def _now():
    return iso(datetime.now(timezone.utc))


def get_items(kind, force=False):
    """kind: 'news' or 'articles'."""
    def build():
        srcs = [s for s in load_sources()["feeds"] if s.get("kind", "news") == kind]
        items, errors = _gather(srcs, parse_articles)
        return {"items": _sorted(_dedupe(items)), "errors": errors, "updated": _now(),
                "sources": [s["name"] for s in srcs]}
    return CACHE.get(("items", kind), NEWS_TTL, build, force)


def get_podcasts(force=False):
    def build():
        shows = load_sources()["podcasts"]
        eps, errors = _gather(shows, parse_podcast)
        return {"items": _sorted(_dedupe(eps)), "errors": errors, "updated": _now(),
                "shows": [s["name"] for s in shows]}
    return CACHE.get(("podcasts",), PODCAST_TTL, build, force)


# ---------------------------------------------------------------- local analysis reports
def analysis_dirs():
    return [(APP_DIR / d).resolve() for d in load_sources().get("analysis_dirs", [])]


def _first(pattern, text):
    m = re.search(pattern, text, re.I | re.S)
    return clean(m.group(1)) if m else ""


def get_analysis():
    """Reports saved as HTML in the analysis folders, newest first."""
    out = []
    for i, base in enumerate(analysis_dirs()):
        if not base.is_dir():
            continue
        for f in base.glob("*.html"):
            head = f.read_text(encoding="utf-8", errors="replace")[:20000]
            m = re.match(r"(\d{4}-\d{2}-\d{2})\s+(.+)\.html$", f.name)
            title = _first(r"<title>(.*?)</title>", head) or f.stem
            headline = _first(r"<h1[^>]*>(.*?)</h1>", head)
            summary = clean(_first(r'<p class="deck"[^>]*>(.*?)</p>', head), 220)
            out.append({
                "title": title,
                "headline": headline,
                "summary": summary,
                "date": m.group(1) if m else None,
                "folder": base.name,
                "url": f"/reports/{i}/{urllib.request.quote(f.name)}",
                "teams": tag_teams(f"{title} {headline} {summary}"),
            })
    return {"items": sorted(out, key=lambda r: r["date"] or "", reverse=True)}
