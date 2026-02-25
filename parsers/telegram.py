import logging
from datetime import datetime, timedelta, timezone

from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.tl.types import Message

from db.storage import is_seen
from parsers.models import Post

logger = logging.getLogger(__name__)

_client: TelegramClient | None = None


def get_client(api_id: int, api_hash: str, session_string: str) -> TelegramClient:
    global _client
    if _client is None:
        _client = TelegramClient(
            StringSession(session_string),
            api_id,
            api_hash,
        )
    return _client


async def fetch_channel(
    username: str,
    source_name: str,
    client: TelegramClient,
    lookback_hours: int = 24,
    limit: int = 50,
) -> list[Post]:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)
    posts: list[Post] = []

    try:
        if not client.is_connected():
            await client.connect()

        async for message in client.iter_messages(username, limit=limit):
            if not isinstance(message, Message):
                continue
            if message.date and message.date.replace(tzinfo=timezone.utc) < cutoff:
                break

            post_id = f"{username}_{message.id}"
            if await is_seen(post_id):
                continue

            text = message.text or ""
            if not text.strip():
                continue

            title = text[:80].replace("\n", " ").strip()
            url = f"https://t.me/{username.lstrip('@')}/{message.id}"

            posts.append(Post(
                id=post_id,
                title=title,
                url=url,
                text=text[:1000],
                source=source_name,
                published_at=message.date.replace(tzinfo=timezone.utc) if message.date else datetime.now(timezone.utc),
            ))

    except Exception as e:
        logger.warning(f"TG channel fetch error [{username}]: {e}")

    logger.info(f"TG [{source_name}]: {len(posts)} new posts")
    return posts
