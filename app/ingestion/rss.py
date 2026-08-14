import re
import feedparser
import httpx
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import List, Optional

from app.config import config
from app.ingestion.models import RawArticle


def _source_id(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _parse_date(entry) -> Optional[datetime]:
    for attr in ("published", "updated"):
        val = getattr(entry, attr, None)
        if val:
            try:
                return parsedate_to_datetime(val)
            except Exception:
                pass
    if hasattr(entry, "published_parsed") and entry.published_parsed:
        return datetime(*entry.published_parsed[:6])
    return None


def _extract_summary(entry) -> Optional[str]:
    for attr in ("summary", "description"):
        val = getattr(entry, attr, None)
        if val:
            # strip HTML tags
            return re.sub(r"<[^>]+>", "", val).strip() or None
    return None


_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; news-provider/1.0)"}


_archive_cfg = config.get("archive", {})
_ARCHIVE_BASE = _archive_cfg.get("base_url", "https://archive.ph/newest/")
_PAYWALLED = set(_archive_cfg.get("paywalled_sources", []))


def _article_url(source_id: str, url: str) -> str:
    if source_id in _PAYWALLED:
        return _ARCHIVE_BASE + url
    return url


def fetch_rss(category: str, feed_cfg: dict) -> List[RawArticle]:
    source_id = _source_id(feed_cfg["name"])
    try:
        r = httpx.get(feed_cfg["url"], headers=_HEADERS, timeout=10, follow_redirects=True)
        parsed = feedparser.parse(r.text)
    except Exception:
        return []

    articles = []
    for entry in parsed.entries:
        url = getattr(entry, "link", None)
        title = getattr(entry, "title", None)
        if not url or not title:
            continue
        if not url.startswith(("http://", "https://")):
            continue
        articles.append(RawArticle(
            title=title.strip(),
            url=_article_url(source_id, url.strip()),
            source=source_id,
            category=category,
            summary=_extract_summary(entry),
            author=getattr(entry, "author", None),
            published_at=_parse_date(entry),
        ))
    return articles


def fetch_all_rss() -> List[RawArticle]:
    results = []
    for category, feeds in config["rss_feeds"].items():
        for feed_cfg in feeds:
            results.extend(fetch_rss(category, feed_cfg))
    return results
