from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional


@dataclass
class RawArticle:
    title: str
    url: str
    source: str           # machine-readable source id, e.g. "bloomberg_rss"
    category: str         # "tech" | "finance"
    summary: Optional[str] = None
    author: Optional[str] = None
    published_at: Optional[datetime] = None
    tags: List[str] = field(default_factory=list)
