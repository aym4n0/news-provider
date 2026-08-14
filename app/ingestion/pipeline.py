from datetime import datetime
from typing import List

from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.db import Session, Article
from app.ingestion.dedup import deduplicate, assign_ids
from app.ingestion.rss import fetch_all_rss
from app.ingestion.hackernews import fetch_hackernews
from app.ingestion.quantocracy import fetch_quantocracy


def run_ingestion() -> int:
    """Fetch from all sources, deduplicate, and persist. Returns count of new articles."""
    raw = []
    raw.extend(fetch_all_rss())
    raw.extend(fetch_hackernews())
    raw.extend(fetch_quantocracy())

    unique = deduplicate(raw)
    id_articles = assign_ids(unique)

    with Session() as session:
        new_count = 0
        for article_id, article in id_articles:
            stmt = sqlite_insert(Article).values(
                id=article_id,
                title=article.title,
                url=article.url,
                source=article.source,
                author=article.author,
                category=article.category,
                tags=article.tags,
                summary=article.summary,
                published_at=article.published_at,
                fetched_at=datetime.utcnow(),
                final_score=None,
            ).on_conflict_do_nothing(index_elements=["id"])
            result = session.execute(stmt)
            new_count += result.rowcount
        session.commit()

    return new_count
