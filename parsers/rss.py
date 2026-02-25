import hashlib
import logging
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import feedparser

from db.storage import is_seen
from parsers.models import Post

logger = logging.getLogger(__name__)


def _parse_published(entry) -> datetime:
    for attr in ("published_parsed", "updated_parsed"):
        val = getattr(entry, attr, None)
        if val:
            try:
                return datetime(*val[:6], tzinfo=timezone.utc)
            except Exception:
                pass
    return datetime.now(timezone.utc)


def _post_id(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()[:32]


def _entry_text(entry) -> str:
    summary = getattr(entry, "summary", "") or ""
    content = ""
    if hasattr(entry, "content") and entry.content:
        content = entry.content[0].get("value", "")
    text = content or summary
    # Strip HTML tags simply
    import re
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:1000]


async def fetch_rss(url: str, source_name: str, lookback_hours: int = 24) -> list[Post]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
    posts: list[Post] = []

    try:
        feed = feedparser.parse(url)
    except Exception as e:
        logger.warning(f"RSS fetch error [{source_name}]: {e}")
        return posts

    for entry in feed.entries:
        link = getattr(entry, "link", "") or url
        post_id = _post_id(link)

        if await is_seen(post_id):
            continue

        published = _parse_published(entry)
        if published < cutoff:
            continue

        title = getattr(entry, "title", "").strip()
        text = _entry_text(entry)

        posts.append(Post(
            id=post_id,
            title=title,
            url=link,
            text=text,
            source=source_name,
            published_at=published,
        ))

    logger.info(f"RSS [{source_name}]: {len(posts)} new posts")
    return posts
