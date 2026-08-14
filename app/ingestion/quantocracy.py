import httpx
import feedparser
from typing import List
from bs4 import BeautifulSoup

from app.ingestion.models import RawArticle

_FEED_URL = "https://quantocracy.com/feed/"
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; news-provider/1.0)"}


def _extract_links(digest_url: str) -> List[RawArticle]:
    try:
        r = httpx.get(digest_url, headers=_HEADERS, timeout=10, follow_redirects=True)
        soup = BeautifulSoup(r.text, "html.parser")
        articles = []
        seen = set()
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            title = a.get_text(strip=True)
            if (
                href.startswith("http")
                and "quantocracy.com" not in href
                and len(title) > 20
                and href not in seen
            ):
                seen.add(href)
                articles.append(RawArticle(
                    title=title,
                    url=href,
                    source="quantocracy",
                    category="finance",
                    summary=None,
                    author=None,
                    published_at=None,
                ))
        return articles
    except Exception:
        return []


def fetch_quantocracy() -> List[RawArticle]:
    try:
        r = httpx.get(_FEED_URL, headers=_HEADERS, timeout=10, follow_redirects=True)
        feed = feedparser.parse(r.text)
    except Exception:
        return []

    articles = []
    for entry in feed.entries[:3]:  # last 3 digests
        articles.extend(_extract_links(entry.link))
    return articles
