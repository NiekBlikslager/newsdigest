"""Step 1: fetch RSS feeds and keep only recent items."""
import calendar
import hashlib
import html
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import feedparser
import requests

USER_AGENT = "Mozilla/5.0 (compatible; personal-newsdigest/1.0)"
TIMEOUT = 30  # seconds per feed


def clean_text(text: str, max_len: int = 300) -> str:
    """Strip HTML tags and whitespace from a feed summary and shorten it."""
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_len] + ("…" if len(text) > max_len else "")


def item_id(link: str, title: str) -> str:
    """Short stable id for an item (also usable later for thumbs up/down feedback)."""
    return hashlib.sha1((link or title).encode("utf-8")).hexdigest()[:10]


def entry_time(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        t = entry.get(key)
        if t:
            return datetime.fromtimestamp(calendar.timegm(t), tz=timezone.utc)
    return None


def fetch_feed(source: dict) -> list[dict]:
    """Fetch one feed. Raises on network/parse errors; caller handles that."""
    resp = requests.get(source["url"], headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
    resp.raise_for_status()
    feed = feedparser.parse(resp.content)
    if not feed.entries:
        raise ValueError("feed has no entries")
    items = []
    for entry in feed.entries[: source.get("max_items", 25)]:
        title = clean_text(entry.get("title", ""), 200)
        link = entry.get("link", "")
        if not title or not link:
            continue
        items.append({
            "id": item_id(link, title),
            "title": title,
            "link": link,
            "source": source["name"],
            "category": source.get("category", ""),
            "paywall": bool(source.get("paywall", False)),
            "published": entry_time(entry),
            "summary": clean_text(entry.get("summary", "")),
        })
    return items


def collect(sources: list[dict], hours: int) -> tuple[list[dict], list[str]]:
    """Fetch all feeds in parallel. Returns (recent items, names of failed sources)."""
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    items, failed = [], []

    def safe_fetch(source):
        try:
            return source, fetch_feed(source), None
        except Exception as e:  # one broken feed must not stop the run
            return source, [], e

    with ThreadPoolExecutor(max_workers=12) as pool:
        for source, fetched, error in pool.map(safe_fetch, sources):
            if error:
                print(f"  ! {source['name']}: {type(error).__name__}: {error}")
                failed.append(source["name"])
                continue
            # Items without a date are kept (some feeds omit dates).
            recent = [i for i in fetched if i["published"] is None or i["published"] >= cutoff]
            print(f"  {source['name']}: {len(recent)} recent / {len(fetched)}")
            items.extend(recent)
    return items, failed


def article_text(page: str, max_chars: int) -> str:
    """Rough main text of an article page: all paragraphs of some length."""
    page = re.sub(r"(?is)<(script|style|noscript|nav|footer|aside|form)\b.*?</\1>", " ", page)
    paragraphs = [clean_text(p, 5000) for p in re.findall(r"(?is)<p\b[^>]*>(.*?)</p>", page)]
    text = " ".join(dict.fromkeys(p for p in paragraphs if len(p) >= 60))
    return text[:max_chars] if len(text) >= 300 else ""  # less is a cookie wall or video page


def add_article_texts(groups: list[dict], max_chars: int) -> int:
    """Put the text of one open (non-paywalled) article in g["text"], so the compose model
    has enough facts for a full paragraph. Failures are fine: then only the feed summary
    is used. Returns the number of stories with a text."""
    def fetch(g):
        for link in [it["link"] for it in [g, *g["others"]] if not it["paywall"]][:2]:
            try:
                resp = requests.get(link, headers={"User-Agent": USER_AGENT}, timeout=10)
                resp.raise_for_status()
                if "charset" not in resp.headers.get("Content-Type", "").lower():
                    resp.encoding = "utf-8"
                text = article_text(resp.text, max_chars)
            except Exception:  # one unreadable page must not stop the run
                continue
            if text:
                return text
        return ""

    with ThreadPoolExecutor(max_workers=12) as pool:
        for g, text in zip(groups, pool.map(fetch, groups)):
            g["text"] = text
    return sum(1 for g in groups if g["text"])
