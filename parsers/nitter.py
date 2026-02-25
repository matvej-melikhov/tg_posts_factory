import logging

from parsers.models import Post
from parsers.rss import fetch_rss

logger = logging.getLogger(__name__)

# Публичные Nitter-зеркала (пробуем по порядку)
NITTER_MIRRORS = [
    "https://nitter.privacydev.net",
    "https://nitter.poast.org",
    "https://nitter.1d4.us",
]


async def fetch_nitter(username: str, source_name: str, lookback_hours: int = 24) -> list[Post]:
    for mirror in NITTER_MIRRORS:
        rss_url = f"{mirror}/{username}/rss"
        try:
            posts = await fetch_rss(rss_url, source_name=source_name, lookback_hours=lookback_hours)
            if posts is not None:
                return posts
        except Exception as e:
            logger.warning(f"Nitter mirror {mirror} failed for @{username}: {e}")
            continue

    logger.error(f"All Nitter mirrors failed for @{username}")
    return []
