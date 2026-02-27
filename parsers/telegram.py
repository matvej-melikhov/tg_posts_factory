import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from telethon import TelegramClient
from telethon.sessions import StringSession
from telethon.tl.types import (
    Message,
    MessageMediaDocument,
    MessageMediaPhoto,
)

from db.storage import is_seen
from parsers.models import MediaItem, Post

logger = logging.getLogger(__name__)

MEDIA_DIR = Path("data/media")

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


async def _download_media(client: TelegramClient, message: Message) -> list[MediaItem]:
    media_items = []
    if not message.media:
        return media_items

    MEDIA_DIR.mkdir(parents=True, exist_ok=True)

    if isinstance(message.media, MessageMediaPhoto):
        filename = f"{uuid.uuid4().hex}.jpg"
        filepath = MEDIA_DIR / filename
        await client.download_media(message.media, file=str(filepath))
        media_items.append(MediaItem(type="photo", file_path=str(filepath)))

    elif isinstance(message.media, MessageMediaDocument):
        doc = message.media.document
        if doc and doc.mime_type:
            if doc.mime_type.startswith("video/"):
                ext = doc.mime_type.split("/")[-1]
                filename = f"{uuid.uuid4().hex}.{ext}"
                filepath = MEDIA_DIR / filename
                await client.download_media(message.media, file=str(filepath))
                media_items.append(MediaItem(type="video", file_path=str(filepath)))
            elif doc.mime_type.startswith("image/"):
                ext = doc.mime_type.split("/")[-1]
                filename = f"{uuid.uuid4().hex}.{ext}"
                filepath = MEDIA_DIR / filename
                await client.download_media(message.media, file=str(filepath))
                media_items.append(MediaItem(type="photo", file_path=str(filepath)))

    return media_items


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

        # Collect all messages first, then group albums by grouped_id
        raw_messages: list[Message] = []
        async for message in client.iter_messages(username, limit=limit):
            if not isinstance(message, Message):
                continue
            if message.date and message.date.replace(tzinfo=timezone.utc) < cutoff:
                break
            raw_messages.append(message)

        # Group album messages (same grouped_id) together
        albums: dict[int, list[Message]] = {}
        standalone: list[Message] = []
        for msg in raw_messages:
            if msg.grouped_id:
                albums.setdefault(msg.grouped_id, []).append(msg)
            else:
                standalone.append(msg)

        # Process standalone messages
        for message in standalone:
            post_id = f"{username}_{message.id}"
            if await is_seen(post_id):
                continue

            text = message.text or ""
            if not text.strip():
                continue

            title = text[:80].replace("\n", " ").strip()
            url = f"https://t.me/{username.lstrip('@')}/{message.id}"
            media = await _download_media(client, message)

            posts.append(Post(
                id=post_id,
                title=title,
                url=url,
                text=text[:1000],
                source=source_name,
                published_at=message.date.replace(tzinfo=timezone.utc) if message.date else datetime.now(timezone.utc),
                media=media,
            ))

        # Process albums — merge into one post with all media
        for group_id, group_msgs in albums.items():
            group_msgs.sort(key=lambda m: m.id)
            # Use the first message with text as the main one, or first overall
            main_msg = next((m for m in group_msgs if m.text and m.text.strip()), group_msgs[0])
            post_id = f"{username}_{main_msg.id}"
            if await is_seen(post_id):
                continue

            text = main_msg.text or ""
            if not text.strip():
                # Album with no text at all — skip
                continue

            title = text[:80].replace("\n", " ").strip()
            url = f"https://t.me/{username.lstrip('@')}/{main_msg.id}"

            # Download media from all messages in the album
            all_media: list[MediaItem] = []
            for msg in group_msgs:
                all_media.extend(await _download_media(client, msg))

            posts.append(Post(
                id=post_id,
                title=title,
                url=url,
                text=text[:1000],
                source=source_name,
                published_at=main_msg.date.replace(tzinfo=timezone.utc) if main_msg.date else datetime.now(timezone.utc),
                media=all_media,
            ))

    except Exception as e:
        logger.warning(f"TG channel fetch error [{username}]: {e}")

    logger.info(f"TG [{source_name}]: {len(posts)} new posts")
    return posts
