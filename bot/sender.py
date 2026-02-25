import asyncio
import logging
from typing import TYPE_CHECKING

import yaml

from ai.generator import generate_preset
from ai.ranker import rank_posts
from db.storage import mark_seen_batch
from parsers.nitter import fetch_nitter
from parsers.rss import fetch_rss

if TYPE_CHECKING:
    from aiogram import Bot
    from telethon import TelegramClient

logger = logging.getLogger(__name__)


def load_sources(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return {
            "rss": data.get("rss") or [],
            "nitter": data.get("nitter") or [],
            "telegram": data.get("telegram") or [],
        }
    except FileNotFoundError:
        logger.error(f"sources.yaml not found at {path}")
        return {"rss": [], "nitter": [], "telegram": []}


async def collect_all_posts(sources: dict, lookback_hours: int, tg_client=None) -> list:
    tasks = []

    for item in sources["rss"]:
        tasks.append(fetch_rss(item["url"], item["name"], lookback_hours))

    for item in sources["nitter"]:
        tasks.append(fetch_nitter(item["username"], item["name"], lookback_hours))

    if tg_client and sources["telegram"]:
        from parsers.telegram import fetch_channel
        for item in sources["telegram"]:
            tasks.append(fetch_channel(item["username"], item["name"], tg_client, lookback_hours))

    results = await asyncio.gather(*tasks, return_exceptions=True)

    all_posts = []
    for r in results:
        if isinstance(r, Exception):
            logger.warning(f"Source error: {r}")
        else:
            all_posts.extend(r)

    return all_posts


async def run_pipeline(
    bot: "Bot",
    owner_chat_id: int,
    sources_path: str,
    references_path: str,
    api_key: str,
    model: str,
    base_url: str,
    top_n: int,
    lookback_hours: int,
    tg_client=None,
) -> int:
    sources = load_sources(sources_path)
    all_posts = await collect_all_posts(sources, lookback_hours, tg_client)

    if not all_posts:
        await bot.send_message(owner_chat_id, "Нет новых постов за последние {} ч.".format(lookback_hours))
        return 0

    logger.info(f"Collected {len(all_posts)} new posts total")

    top_posts = await rank_posts(all_posts, top_n, api_key, model, base_url)

    # Mark all collected posts as seen (not just top-5) to avoid reprocessing
    await mark_seen_batch([(p.id, p.source) for p in all_posts])

    await bot.send_message(
        owner_chat_id,
        f"Топ-{len(top_posts)} из {len(all_posts)} постов:"
    )

    for i, post in enumerate(top_posts, 1):
        preset = await generate_preset(post, references_path, api_key, model, base_url)
        header = f"[{i}/{len(top_posts)}] • {post.source}"
        await bot.send_message(owner_chat_id, f"{header}\n\n{preset}")
        await asyncio.sleep(0.5)

    return len(top_posts)
