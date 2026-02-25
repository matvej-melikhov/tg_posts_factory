from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class MediaItem:
    """Медиа-файл из поста (фото, видео)."""
    type: str  # "photo" or "video"
    url: str = ""  # URL для скачивания (RSS/Nitter)
    file_id: str = ""  # Telegram file_id (для TG-постов)
    file_path: str = ""  # локальный путь (после скачивания)


@dataclass
class Post:
    id: str
    title: str
    url: str
    text: str
    source: str
    published_at: datetime = field(default_factory=datetime.utcnow)
    media: list[MediaItem] = field(default_factory=list)
