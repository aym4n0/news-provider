from pathlib import Path
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    create_engine, Column, String, Float, Integer,
    DateTime, Text, JSON, ForeignKey, UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker

_DB_PATH = Path(__file__).parent.parent / "data" / "news.db"
_DB_PATH.parent.mkdir(exist_ok=True)

engine = create_engine(f"sqlite:///{_DB_PATH}", connect_args={"check_same_thread": False})
Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


class Article(Base):
    __tablename__ = "articles"

    id = Column(String, primary_key=True)          # sha256 of canonical url
    title = Column(String, nullable=False)
    url = Column(String, nullable=False, unique=True)
    source = Column(String, nullable=False)        # e.g. "bloomberg_rss", "r/quant"
    author = Column(String, nullable=True)         # nullable — not always available
    category = Column(String, nullable=False)      # "tech" | "finance"
    tags = Column(JSON, default=list)              # list of topic sub-tags
    summary = Column(Text, nullable=True)
    published_at = Column(DateTime, nullable=True)
    fetched_at = Column(DateTime, default=datetime.utcnow)
    final_score = Column(Float, nullable=True)

    ratings = relationship("Rating", back_populates="article", cascade="all, delete-orphan")


class Rating(Base):
    __tablename__ = "ratings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    article_id = Column(String, ForeignKey("articles.id"), nullable=False)
    rating = Column(Float, nullable=False)         # 0–10
    rated_at = Column(DateTime, default=datetime.utcnow)

    article = relationship("Article", back_populates="ratings")


class Arm(Base):
    """One row per (entity_type, entity_id) pair — persists Thompson Sampling state."""
    __tablename__ = "arms"

    id = Column(Integer, primary_key=True, autoincrement=True)
    entity_type = Column(String, nullable=False)   # "source" | "category" | "author"
    entity_id = Column(String, nullable=False)     # e.g. "bloomberg_rss", "finance", "@bennpeifert"
    alpha = Column(Float, default=1.0)
    beta = Column(Float, default=1.0)
    n_ratings = Column(Integer, default=0)

    __table_args__ = (UniqueConstraint("entity_type", "entity_id"),)


def init_db() -> None:
    Base.metadata.create_all(engine)
