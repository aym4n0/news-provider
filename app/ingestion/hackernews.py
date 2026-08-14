import httpx
from datetime import datetime, timezone
from typing import List

from app.config import config
from app.ingestion.models import RawArticle

_BASE = "https://hacker-news.firebaseio.com/v0"


def fetch_hackernews() -> List[RawArticle]:
    if not config.get("hacker_news", {}).get("enabled", True):
        return []

    top_n = config["hacker_news"].get("top_n", 30)
    articles = []

    try:
        with httpx.Client(timeout=10) as client:
            ids = client.get(f"{_BASE}/topstories.json").json()[:top_n]
            for story_id in ids:
                item = client.get(f"{_BASE}/item/{story_id}.json").json()
                if not item or item.get("type") != "story":
                    continue
                url = item.get("url")
                title = item.get("title")
                if not url or not title:
                    continue
                if not url.startswith(("http://", "https://")):
                    continue
                published_at = None
                if ts := item.get("time"):
                    published_at = datetime.fromtimestamp(ts, tz=timezone.utc)
                articles.append(RawArticle(
                    title=title,
                    url=url,
                    source="hackernews",
                    category="tech",
                    summary=None,
                    author=item.get("by"),
                    published_at=published_at,
                ))
    except Exception:
        pass

    return articles
