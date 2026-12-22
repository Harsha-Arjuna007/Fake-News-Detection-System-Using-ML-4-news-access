"""Live multilingual RSS news feed aggregator.

Fetches ONLY authentic articles from configured public Indian & global RSS feeds.
Never invents news headlines, photos, or dates. Reports honest online/offline status per feed.
"""

from __future__ import annotations

import calendar
import hashlib
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Dict, List, Optional
from urllib.parse import urlparse

import feedparser
import requests
from bs4 import BeautifulSoup

from config import Config, RSS_FEEDS
from database import Database
from text_processor import strip_html

IMG_SRC_RE = re.compile(r'<img[^>]+src=["\']([^"\']+)["\']', re.IGNORECASE)


def _make_article_id(feed_id: str, link: str, title: str) -> str:
    raw = f"{feed_id}|{link}|{title}".encode("utf-8", errors="ignore")
    return hashlib.sha1(raw).hexdigest()[:16]


def _extract_image_url(entry) -> str:
    """Extract authentic photograph URL supplied by the publisher's RSS entry."""
    # 1. media:content
    for media in entry.get("media_content", []) or []:
        url = (media.get("url") or "").strip()
        mtype = (media.get("type") or "").lower()
        medium = (media.get("medium") or "").lower()
        if url.startswith(("http://", "https://")) and (
            medium == "image" or mtype.startswith("image/") or re.search(r"\.(jpe?g|png|webp)(\?|$)", url, re.I)
        ):
            return url

    # 2. media:thumbnail
    for thumb in entry.get("media_thumbnail", []) or []:
        url = (thumb.get("url") or "").strip()
        if url.startswith(("http://", "https://")):
            return url

    # 3. enclosures / links with image mime type
    for enc in entry.get("enclosures", []) or []:
        url = (enc.get("href") or enc.get("url") or "").strip()
        mtype = (enc.get("type") or "").lower()
        if url.startswith(("http://", "https://")) and mtype.startswith("image/"):
            return url

    for link in entry.get("links", []) or []:
        url = (link.get("href") or "").strip()
        mtype = (link.get("type") or "").lower()
        if url.startswith(("http://", "https://")) and mtype.startswith("image/"):
            return url

    # 4. Embedded <img> inside RSS description/content HTML
    html_blobs = []
    if entry.get("summary"):
        html_blobs.append(entry["summary"])
    for c in entry.get("content", []) or []:
        if c.get("value"):
            html_blobs.append(c["value"])

    for blob in html_blobs:
        match = IMG_SRC_RE.search(blob)
        if match:
            candidate = match.group(1).strip()
            if candidate.startswith(("http://", "https://")) and "pixel" not in candidate.lower() and "1x1" not in candidate:
                return candidate

    return ""


def _parse_timestamp(entry) -> tuple[str, int]:
    """Return human-readable IST-friendly formatted timestamp and epoch int."""
    struct_time = entry.get("published_parsed") or entry.get("updated_parsed")
    if struct_time:
        try:
            ts = int(calendar.timegm(struct_time))
            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
            return dt.strftime("%d %b %Y, %H:%M UTC"), ts
        except Exception:
            pass
    raw_pub = strip_html(entry.get("published") or entry.get("updated") or "")
    return raw_pub[:36] if raw_pub else "Recent", 0


class RSSService:
    """Thread-safe RSS feed aggregator backed by SQLite caching."""

    def __init__(self, db: Database, feeds: List[Dict] = RSS_FEEDS):
        self.db = db
        self.feeds = feeds
        self.feed_map = {f["id"]: f for f in feeds}
        self._last_refresh_by_lang: Dict[str, float] = {}
        self._lock = threading.Lock()
        self._headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 "
                "TheBharatRSS/1.0"
            ),
            "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
        }
        self._seed_feed_registry()

    def _seed_feed_registry(self) -> None:
        # Remove any old unauthorized feeds (The Hindu, Indian Express, Livemint, etc.)
        self.db.prune_feeds_not_in(set(self.feed_map.keys()))
        existing_ids = {row["feed_id"] for row in self.db.get_all_feed_statuses()}
        for f in self.feeds:
            if f["id"] not in existing_ids:
                self.db.upsert_feed_status({
                    "feed_id": f["id"],
                    "name": f["name"],
                    "language": f["language"],
                    "category": f["category"],
                    "url": f["url"],
                    "status": "pending",
                    "article_count": 0,
                    "latency_ms": 0,
                    "error_message": "Not fetched yet",
                })

    def fetch_single_feed(self, feed: Dict) -> Dict:
        """Fetch and parse one RSS feed URL safely."""
        start = time.monotonic()
        feed_id = feed["id"]
        try:
            resp = requests.get(
                feed["url"],
                headers=self._headers,
                timeout=Config.RSS_REQUEST_TIMEOUT,
            )
            latency_ms = int((time.monotonic() - start) * 1000)
            resp.raise_for_status()

            parsed = feedparser.parse(resp.content)
            entries = parsed.entries or []
            articles: List[Dict] = []
            seen_titles = set()

            for entry in entries[: Config.RSS_MAX_ITEMS_PER_FEED]:
                title = strip_html(entry.get("title", ""))
                link = (entry.get("link") or "").strip()
                if not title or not link.startswith(("http://", "https://")):
                    continue

                # Clean Google News trailing " - Source" nicely for display while keeping full attribution
                source_name = feed["name"]
                if hasattr(entry, "source") and entry.source.get("title"):
                    source_name = strip_html(entry.source["title"])

                sig = title.lower()[:80]
                if sig in seen_titles:
                    continue
                seen_titles.add(sig)

                raw_summary = entry.get("summary") or entry.get("description") or ""
                summary = strip_html(raw_summary)
                if len(summary) > 280:
                    summary = summary[:277].rsplit(" ", 1)[0] + "..."

                image_url = _extract_image_url(entry)
                pub_label, pub_ts = _parse_timestamp(entry)
                domain = urlparse(link).netloc.lower().lstrip("www.")

                articles.append({
                    "id": _make_article_id(feed_id, link, title),
                    "feed_id": feed_id,
                    "source_name": source_name,
                    "source_domain": domain,
                    "language": feed["language"],
                    "category": feed["category"],
                    "title": title,
                    "summary": summary,
                    "link": link,
                    "image_url": image_url,
                    "published_at": pub_label,
                    "published_ts": pub_ts,
                })

            self.db.replace_feed_articles(feed_id, articles)
            status_entry = {
                "feed_id": feed_id,
                "name": feed["name"],
                "language": feed["language"],
                "category": feed["category"],
                "url": feed["url"],
                "status": "online" if articles else "empty",
                "article_count": len(articles),
                "latency_ms": latency_ms,
                "error_message": "" if articles else "Feed responded with zero entries",
            }
            self.db.upsert_feed_status(status_entry)
            return status_entry

        except requests.Timeout:
            latency_ms = int((time.monotonic() - start) * 1000)
            status_entry = {
                "feed_id": feed_id,
                "name": feed["name"],
                "language": feed["language"],
                "category": feed["category"],
                "url": feed["url"],
                "status": "offline",
                "article_count": 0,
                "latency_ms": latency_ms,
                "error_message": "Request timed out",
            }
            self.db.upsert_feed_status(status_entry)
            return status_entry
        except Exception as exc:
            latency_ms = int((time.monotonic() - start) * 1000)
            status_entry = {
                "feed_id": feed_id,
                "name": feed["name"],
                "language": feed["language"],
                "category": feed["category"],
                "url": feed["url"],
                "status": "offline",
                "article_count": 0,
                "latency_ms": latency_ms,
                "error_message": str(exc)[:180],
            }
            self.db.upsert_feed_status(status_entry)
            return status_entry

    def refresh_language(self, language: str = "en", force: bool = False) -> Dict:
        """Refresh all enabled feeds for a language if cache TTL has expired (or force=True)."""
        now = time.time()
        with self._lock:
            last = self._last_refresh_by_lang.get(language, 0.0)
            if not force and (now - last) < Config.RSS_CACHE_TTL:
                return {"refreshed": False, "language": language}
            self._last_refresh_by_lang[language] = now

        disabled = self.db.get_disabled_feed_ids()
        targets = [f for f in self.feeds if f["language"] == language and f["id"] not in disabled]
        results = []
        if targets:
            with ThreadPoolExecutor(max_workers=min(8, len(targets))) as pool:
                futures = [pool.submit(self.fetch_single_feed, feed) for feed in targets]
                for fut in as_completed(futures):
                    results.append(fut.result())

        online = sum(1 for r in results if r["status"] == "online")
        return {
            "refreshed": True,
            "language": language,
            "checked": len(results),
            "online": online,
            "offline": len(results) - online,
        }

    def refresh_all_languages(self, force: bool = False) -> Dict:
        """Refresh all 4 authorized news sources across English, Hindi, and Telugu."""
        results = []
        for lang in ("en", "hi", "te"):
            results.append(self.refresh_language(language=lang, force=force))
        return {"ok": True, "languages": results}

    def refresh_single_by_id(self, feed_id: str) -> Optional[Dict]:
        feed = self.feed_map.get(feed_id)
        if not feed:
            return None
        return self.fetch_single_feed(feed)

    def get_language_health_summary(self, language: str = "en") -> Dict:
        statuses = [s for s in self.db.get_all_feed_statuses() if s["language"] == language]
        online = sum(1 for s in statuses if s["status"] == "online" and s["enabled"])
        offline = sum(1 for s in statuses if s["status"] == "offline" and s["enabled"])
        pending = sum(1 for s in statuses if s["status"] == "pending" and s["enabled"])
        enabled_total = sum(1 for s in statuses if s["enabled"])
        return {
            "total": enabled_total,
            "online": online,
            "offline": offline,
            "pending": pending,
            "any_online": online > 0,
            "feeds": statuses,
        }

    def get_homepage_data(self, language: str = "en", auto_refresh: bool = True) -> Dict:
        """Assemble genuine live news buckets for every homepage section."""
        if auto_refresh:
            self.refresh_language(language=language, force=False)

        all_recent = self.db.get_articles(language=language, limit=80)
        by_category: Dict[str, List[Dict]] = {}
        for cat in ("india", "world", "business", "technology", "sports", "entertainment", "education"):
            by_category[cat] = self.db.get_articles(language=language, category=cat, limit=6)

        # Pick a strong lead story that actually has a real photograph when available
        featured = None
        for art in all_recent:
            if art.get("image_url"):
                featured = art
                break
        if not featured and all_recent:
            featured = all_recent[0]

        remaining = [a for a in all_recent if not featured or a["id"] != featured["id"]]
        breaking = all_recent[:10]
        latest = remaining[:8]
        # Trending rail: pick diverse stories across categories with distinct sources
        trending = []
        seen_cats = set()
        for art in remaining:
            if art["category"] not in seen_cats:
                trending.append(art)
                seen_cats.add(art["category"])
            if len(trending) >= 6:
                break
        if len(trending) < 6:
            existing_ids = {a["id"] for a in trending}
            for art in remaining:
                if art["id"] not in existing_ids:
                    trending.append(art)
                if len(trending) >= 6:
                    break

        return {
            "featured": featured,
            "breaking": breaking,
            "latest": latest,
            "trending": trending,
            "categories": by_category,
            "health": self.get_language_health_summary(language),
        }
