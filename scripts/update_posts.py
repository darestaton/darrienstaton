#!/usr/bin/env python3
"""Refresh the "Recent posts" list in index.html from the Substack RSS feed.

Run by .github/workflows/update-posts.yml. Only touches the HTML between the
<!-- posts:start --> and <!-- posts:end --> markers. Standard library only.
"""
import html
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

FEED = "https://darrienstaton.substack.com/feed"
COUNT = 3
PAGE = Path(__file__).resolve().parent.parent / "index.html"
ARROW = ('<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" '
         'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
         '<path d="M5 3h8v8M13 3L3 13"/></svg>')


def fetch(path_or_url):
    if path_or_url.startswith("http"):
        req = urllib.request.Request(path_or_url, headers={"User-Agent": "Mozilla/5.0 (portfolio feed sync)"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read()
    return Path(path_or_url).read_bytes()


def parse(xml_bytes):
    root = ET.fromstring(xml_bytes)
    posts = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        sub = (item.findtext("description") or "").strip()
        when = parsedate_to_datetime(item.findtext("pubDate"))
        when = when.astimezone(ZoneInfo("America/New_York"))
        if title and link.startswith("https://"):
            posts.append((when, title, link, sub))
    posts.sort(key=lambda p: p[0], reverse=True)
    return posts[:COUNT]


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
    src = sys.argv[1] if len(sys.argv) > 1 else FEED
    posts = parse(fetch(src))
    if not posts:
        sys.exit("No posts found in the feed; leaving index.html unchanged.")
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
