from datetime import datetime, date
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
    query = session.query(Article)

    if start:
        query = query.filter(Article.published_at >= datetime.combine(start, datetime.min.time()))
    if end:
        query = query.filter(Article.published_at <= datetime.combine(end, datetime.max.time()))
    if category:
        query = query.filter(Article.category == category.lower())
    if tags:
        tag_list = [t.strip().lower() for t in tags.split(",")]
        for tag in tag_list:
            query = query.filter(Article.tags.contains(tag))

    articles = query.all()
    article_ids = [a.id for a in articles]

    ranked = score_and_rank_articles(article_ids, session)

    # persist final scores
    score_map = dict(ranked)
    for article in articles:
        article.final_score = score_map.get(article.id)
    session.commit()

    sorted_articles = sorted(articles, key=lambda a: a.final_score or 0, reverse=True)

    results = []
    for article in sorted_articles[:limit]:
        latest = (
            session.query(Rating)
            .filter_by(article_id=article.id)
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
