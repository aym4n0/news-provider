import hashlib
import re
from typing import List
from urllib.parse import urlparse, urlunparse

from rapidfuzz import fuzz

from app.config import config
from app.ingestion.models import RawArticle


def _canonical_url(url: str) -> str:
    parsed = urlparse(url)
    # drop fragment and common tracking params
    clean = parsed._replace(fragment="", query="")
    return urlunparse(clean).rstrip("/").lower()


def _article_id(url: str) -> str:
    return hashlib.sha256(_canonical_url(url).encode()).hexdigest()[:16]


def _normalize_title(title: str) -> str:
    return re.sub(r"\s+", " ", title.lower().strip())


def deduplicate(articles: List[RawArticle]) -> List[RawArticle]:
    threshold = config["deduplication"]["title_similarity_threshold"]
    seen_urls: set[str] = set()
    seen_titles: List[str] = []
    unique: List[RawArticle] = []

    for article in articles:
        canonical = _canonical_url(article.url)
        if canonical in seen_urls:
            continue

        norm_title = _normalize_title(article.title)
        duplicate = any(
            fuzz.ratio(norm_title, t) >= threshold
            for t in seen_titles
        )
        if duplicate:
            continue

        seen_urls.add(canonical)
        seen_titles.append(norm_title)
        unique.append(article)

    return unique


def assign_ids(articles: List[RawArticle]) -> List[tuple[str, RawArticle]]:
    """Return (id, article) pairs."""
    return [(_article_id(a.url), a) for a in articles]
