#!/usr/bin/env python3
"""Refresh the "Recent posts" list in index.html from the Substack RSS feed.

Run by .github/workflows/update-posts.yml. Only touches the HTML between the
<!-- posts:start --> and <!-- posts:end --> markers. Standard library only.
"""
import html
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HOST = "https://darrienstaton.substack.com"
# Tried in order until one works. Substack sometimes blocks cloud servers, so there are fallbacks.
SOURCES = [
    ("rss", HOST + "/feed"),
    ("archive", HOST + "/api/v1/archive?sort=new&limit=10"),
    ("rss2json", "https://api.rss2json.com/v1/api.json?rss_url=" + urllib.parse.quote(HOST + "/feed", safe="")),
]
COUNT = 3
PAGE = Path(__file__).resolve().parent.parent / "index.html"
EASTERN = ZoneInfo("America/New_York")
UAS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "python-urllib/3",
    "Feedly/1.0 (+http://www.feedly.com/fetcher.html)",
]
ARROW = ('<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" '
         'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
         '<path d="M5 3h8v8M13 3L3 13"/></svg>')


def fetch(location):
    """Read a local file (for testing) or a URL, trying a few browser-like identities."""
    if not location.startswith("http"):
        return Path(location).read_bytes()
    last = None
    for ua in UAS:
        req = urllib.request.Request(location, headers={
            "User-Agent": ua,
            "Accept": "application/rss+xml, application/xml, application/json, text/xml, */*",
        })
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            last = e
    raise last


def clean(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def parse_rss(data):
    posts = []
    for item in ET.fromstring(data).iter("item"):
        when = parsedate_to_datetime(item.findtext("pubDate")).astimezone(EASTERN)
        posts.append((when, (item.findtext("title") or "").strip(), (item.findtext("link") or "").strip(),
                      clean(item.findtext("description"))))
    return posts


def parse_archive(data):
    posts = []
    for it in json.loads(data):
        when = datetime.fromisoformat(it["post_date"].replace("Z", "+00:00")).astimezone(EASTERN)
        link = it.get("canonical_url") or f"{HOST}/p/{it['slug']}"
        posts.append((when, (it.get("title") or "").strip(), link, clean(it.get("subtitle") or it.get("description"))))
    return posts


def parse_rss2json(data):
    obj = json.loads(data)
    if obj.get("status") != "ok":
        raise ValueError("rss2json said: " + str(obj.get("message")))
    posts = []
    for it in obj["items"]:
        when = datetime.strptime(it["pubDate"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).astimezone(EASTERN)
        sub = clean(it.get("description"))
        posts.append((when, (it.get("title") or "").strip(), (it.get("link") or "").strip(),
                      sub if len(sub) <= 200 else sub[:197].rstrip() + "..."))
    return posts


PARSERS = {"rss": parse_rss, "archive": parse_archive, "rss2json": parse_rss2json}


def get_posts(override=None):
    sources = [("rss", override)] if override else SOURCES
    errors = []
    for kind, location in sources:
        try:
            posts = [p for p in PARSERS[kind](fetch(location)) if p[1] and p[2].startswith("https://")]
            posts.sort(key=lambda p: p[0], reverse=True)
            if posts:
                print(f"Got {len(posts)} posts from {kind}.")
                return posts[:COUNT]
            errors.append(f"{kind}: no posts found")
        except Exception as e:  # noqa: BLE001
            errors.append(f"{kind}: {e}")
            print(f"{kind} failed: {e}")
    sys.exit("All sources failed:\n  " + "\n  ".join(errors))


def li(post):
    when, title, link, sub = post
    date = f"{when.strftime('%b')} {when.day}, {when.year}"
    sub_html = f'\n              <span class="post__sub">{html.escape(sub, quote=False)}</span>' if sub else ""
    return (
        f'            <li><a href="{html.escape(link)}" target="_blank" rel="noopener noreferrer">\n'
        f'              <span class="post__meta">{date}</span>\n'
        f'              <span class="post__title">{html.escape(title, quote=False)}</span>{sub_html}'
        f'<span class="sr-only"> (opens in a new tab)</span>{ARROW}\n'
        f'            </a></li>\n'
    )


def main():
    posts = get_posts(sys.argv[1] if len(sys.argv) > 1 else None)
    page = PAGE.read_text(encoding="utf-8")
    pattern = re.compile(r"(<!-- posts:start[^>]*-->\n).*?(            <!-- posts:end -->)", re.S)
    if not pattern.search(page):
        sys.exit("posts:start / posts:end markers not found in index.html.")
    new = pattern.sub(lambda m: m.group(1) + "".join(li(p) for p in posts) + m.group(2), page)
    if new == page:
        print("Already up to date.")
        return
    PAGE.write_text(new, encoding="utf-8")
    print(f"Updated with {len(posts)} posts.")


if __name__ == "__main__":
    main()
