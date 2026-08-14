import anthropic

from app.config import config
from app.db import Session, Article, Rating


_USER_PROFILE = """
You are scoring news articles for a senior execution quant at a hedge fund.
Their interests:
- Tech: high-level breakthroughs (AI, hardware, software), not niche developer topics
- Finance: major financial news, macro developments, and remarkable quant finance papers
  praised by the quant community (vol, factor investing, systematic strategies, market microstructure)
Return ONLY a float between 0.0 and 1.0 representing relevance. No explanation.
"""


def _build_context(session) -> str:
    recent_ratings = (
        session.query(Rating)
        .order_by(Rating.rated_at.desc())
        .limit(config["llm"]["max_rating_context"])
        .all()
    )
    if not recent_ratings:
        return ""

    lines = ["Recent articles rated by the user (title | source | rating/10):"]
    for r in recent_ratings:
        a = session.get(Article, r.article_id)
        if a:
            lines.append(f"- {a.title} | {a.source} | {r.rating:.1f}/10")
    return "\n".join(lines)


def score_article_llm(article: Article, session) -> float:
    client = anthropic.Anthropic(api_key=config["secrets"]["anthropic"]["api_key"])
    context = _build_context(session)

    prompt = f"""{_USER_PROFILE}

{context}

Article to score:
Title: {article.title}
Source: {article.source}
Category: {article.category}
Summary: {article.summary or 'N/A'}

Score (0.0–1.0):"""

    response = client.messages.create(
        model=config["llm"]["model"],
        max_tokens=10,
        messages=[{"role": "user", "content": prompt}],
    )
    try:
        return float(response.content[0].text.strip())
    except (ValueError, IndexError):
        return 0.5


def score_unscored_articles(session) -> int:
    """Score all articles with llm_score=None. Returns count scored."""
    unscored = session.query(Article).filter(Article.llm_score.is_(None)).all()
    count = 0
    for article in unscored:
        score = score_article_llm(article, session)
        article.llm_score = score
        count += 1
    session.commit()
    return count
