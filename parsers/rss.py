import hashlib
import logging
import re
from datetime import datetime, timedelta, timezone

import feedparser

from db.storage import is_seen
from parsers.models import MediaItem, Post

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
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:1000]


def _extract_media(entry) -> list[MediaItem]:
    """Extract image URLs from RSS entry (enclosures, media:content, og:image)."""
    media = []
    # Check enclosures
    for enc in getattr(entry, "enclosures", []):
        enc_type = enc.get("type", "")
        href = enc.get("href", "")
        if href and enc_type.startswith("image/"):
            media.append(MediaItem(type="photo", url=href))
        elif href and enc_type.startswith("video/"):
            media.append(MediaItem(type="video", url=href))

    # Check media_content
    for mc in getattr(entry, "media_content", []):
        mc_type = mc.get("type", "")
        mc_url = mc.get("url", "")
        if mc_url and ("image" in mc_type or mc_url.endswith((".jpg", ".jpeg", ".png", ".webp"))):
            media.append(MediaItem(type="photo", url=mc_url))

    # Check media_thumbnail
    for mt in getattr(entry, "media_thumbnail", []):
        mt_url = mt.get("url", "")
        if mt_url:
            media.append(MediaItem(type="photo", url=mt_url))

    # Extract first <img> from content as fallback
    if not media:
        raw = ""
        if hasattr(entry, "content") and entry.content:
            raw = entry.content[0].get("value", "")
        if not raw:
            raw = getattr(entry, "summary", "") or ""
        img_match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', raw)
        if img_match:
            media.append(MediaItem(type="photo", url=img_match.group(1)))

    return media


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
        media = _extract_media(entry)

        posts.append(Post(
            id=post_id,
            title=title,
            url=link,
            text=text,
            source=source_name,
            published_at=published,
            media=media,
        ))

    logger.info(f"RSS [{source_name}]: {len(posts)} new posts")
    return posts
