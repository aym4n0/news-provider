import numpy as np
from typing import Optional

from app.config import config
from app.db import Arm, Article


def _get_or_create_arm(session, entity_type: str, entity_id: str, parent_type: Optional[str] = None, parent_id: Optional[str] = None) -> Arm:
    arm = session.query(Arm).filter_by(entity_type=entity_type, entity_id=entity_id).first()
    if arm:
        return arm

    alpha, beta = _cold_start_prior(session, parent_type, parent_id)
    arm = Arm(entity_type=entity_type, entity_id=entity_id, alpha=alpha, beta=beta, n_ratings=0)
    session.add(arm)
    session.flush()
    return arm


def _cold_start_prior(session, parent_type: Optional[str], parent_id: Optional[str]):
    default = config["thompson_sampling"]["default_prior"]
    shrink = config["thompson_sampling"]["cold_start_shrinkage"]

    if parent_type and parent_id:
        parent = session.query(Arm).filter_by(entity_type=parent_type, entity_id=parent_id).first()
        if parent and parent.n_ratings > 0:
            return parent.alpha * shrink, parent.beta * shrink

    return default["alpha"], default["beta"]


def _sample(arm: Arm) -> float:
    return float(np.random.beta(arm.alpha, arm.beta))


def compute_thompson_score(article: Article, session) -> float:
    weights = config["thompson_sampling"]["arm_weights"]

    source_arm = _get_or_create_arm(session, "source", article.source, "category", article.category)
    category_arm = _get_or_create_arm(session, "category", article.category)

    score = (
        weights["source"] * _sample(source_arm)
        + weights["category"] * _sample(category_arm)
    )

    if article.author:
        author_arm = _get_or_create_arm(session, "author", article.author, "source", article.source)
        score = (
            weights["source"] * _sample(source_arm)
            + weights["category"] * _sample(category_arm)
            + weights["author"] * _sample(author_arm)
        )
    else:
        # redistribute author weight evenly to source and category
        extra = weights["author"] / 2
        score = (
            (weights["source"] + extra) * _sample(source_arm)
            + (weights["category"] + extra) * _sample(category_arm)
        )

    return min(max(score, 0.0), 1.0)


def update_arms_from_rating(article: Article, rating: float, session) -> None:
    """Update Beta distributions for source, category, and author arms given a 0-10 rating."""
    reward = rating / 10.0

    for entity_type, entity_id, parent_type, parent_id in [
        ("source", article.source, "category", article.category),
        ("category", article.category, None, None),
        ("author", article.author, "source", article.source) if article.author else (None, None, None, None),
    ]:
        if entity_type is None:
            continue
        arm = _get_or_create_arm(session, entity_type, entity_id, parent_type, parent_id)
        arm.alpha += reward
        arm.beta += (1.0 - reward)
        arm.n_ratings += 1


def score_and_rank_articles(article_ids: list[str], session) -> list[tuple[str, float]]:
    """Return (article_id, final_score) pairs sorted descending."""
    results = []
    for article_id in article_ids:
        article = session.get(Article, article_id)
        if not article:
            continue
        results.append((article_id, compute_thompson_score(article, session)))

    results.sort(key=lambda x: x[1], reverse=True)
    return results
