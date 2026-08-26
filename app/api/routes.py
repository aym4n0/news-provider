from datetime import datetime, date
from itertools import zip_longest
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session as SASession

from app.db import Session, Article, Arm, Rating
from app.ranking.thompson import update_arms_from_rating, score_and_rank_articles
from app.ingestion.pipeline import run_ingestion

router = APIRouter()


def get_session():
    with Session() as session:
        yield session


# ─── Schemas ──────────────────────────────────────────────────────────────────

class ArticleOut(BaseModel):
    id: str
    title: str
    url: str
    source: str
    author: Optional[str]
    category: str
    tags: List[str]
    summary: Optional[str]
    published_at: Optional[datetime]
    final_score: Optional[float]
    user_rating: Optional[float] = None

    model_config = {"from_attributes": True}


class RatingIn(BaseModel):
    rating: float = Field(..., ge=0, le=10)


class ArmOut(BaseModel):
    entity_type: str
    entity_id: str
    alpha: float
    beta: float
    n_ratings: int
    mean: float

    model_config = {"from_attributes": True}


class RefreshOut(BaseModel):
    new_articles: int


# ─── Endpoints ────────────────────────────────────────────────────────────────

@router.get("/news", response_model=List[ArticleOut])
def get_news(
    start: Optional[date] = Query(None, description="Start date (YYYY-MM-DD)"),
    end: Optional[date] = Query(None, description="End date (YYYY-MM-DD)"),
    tags: Optional[str] = Query(None, description="Comma-separated tag filter"),
    category: Optional[str] = Query(None, description="'tech' or 'finance'"),
    limit: int = Query(50, ge=1, le=200),
    session: SASession = Depends(get_session),
):
    def _base_query():
        q = session.query(Article)
        if start:
            q = q.filter(Article.published_at >= datetime.combine(start, datetime.min.time()))
        if end:
            q = q.filter(Article.published_at <= datetime.combine(end, datetime.max.time()))
        if tags:
            for tag in [t.strip().lower() for t in tags.split(",")]:
                q = q.filter(Article.tags.contains(tag))
        return q

    if category:
        # Explicit category filter — rank within that category only
        articles = _base_query().filter(Article.category == category.lower()).all()
        ranked = score_and_rank_articles([a.id for a in articles], session)
        score_map = dict(ranked)
        top_ids = [aid for aid, _ in ranked[:limit]]
    else:
        # Fixed 50/50 split: rank each category independently
        half = limit // 2
        finance = _base_query().filter(Article.category == "finance").all()
        tech = _base_query().filter(Article.category == "tech").all()
        finance_ranked = score_and_rank_articles([a.id for a in finance], session)
        tech_ranked = score_and_rank_articles([a.id for a in tech], session)
        score_map = {**dict(finance_ranked), **dict(tech_ranked)}
        articles = finance + tech
        # Interleave top finance and top tech
        top_ids = [
            aid for pair in zip_longest(
                [aid for aid, _ in finance_ranked[:half]],
                [aid for aid, _ in tech_ranked[:half]],
            )
            for aid in pair if aid
        ]

    # Persist final scores
    article_map = {a.id: a for a in articles}
    for article in articles:
        article.final_score = score_map.get(article.id)
    session.commit()

    results = []
    for article_id in top_ids:
        article = article_map.get(article_id)
        if not article:
            continue
        latest = (
            session.query(Rating)
            .filter_by(article_id=article_id)
            .order_by(Rating.rated_at.desc())
            .first()
        )
        out = ArticleOut.model_validate(article)
        out.user_rating = latest.rating if latest else None
        results.append(out)
    return results


@router.post("/rate/{article_id}", response_model=dict)
def rate_article(
    article_id: str,
    body: RatingIn,
    session: SASession = Depends(get_session),
):
    article = session.get(Article, article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found")

    update_arms_from_rating(article, body.rating, session)
    session.add(Rating(article_id=article_id, rating=body.rating))
    session.commit()
    return {"status": "ok", "article_id": article_id, "rating": body.rating}


@router.post("/refresh", response_model=RefreshOut)
def refresh(session: SASession = Depends(get_session)):
    new_articles = run_ingestion()
    return RefreshOut(new_articles=new_articles)


@router.get("/sources", response_model=List[ArmOut])
def get_sources(session: SASession = Depends(get_session)):
    arms = session.query(Arm).order_by(Arm.entity_type, Arm.n_ratings.desc()).all()
    result = []
    for arm in arms:
        result.append(ArmOut(
            entity_type=arm.entity_type,
            entity_id=arm.entity_id,
            alpha=arm.alpha,
            beta=arm.beta,
            n_ratings=arm.n_ratings,
            mean=arm.alpha / (arm.alpha + arm.beta),
        ))
    return result
