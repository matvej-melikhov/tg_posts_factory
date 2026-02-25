from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Post:
    id: str
    title: str
    url: str
    text: str
    source: str
    published_at: datetime = field(default_factory=datetime.utcnow)
