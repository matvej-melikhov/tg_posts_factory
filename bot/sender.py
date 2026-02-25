import asyncio
import logging
from typing import TYPE_CHECKING

import yaml
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from ai.generator import generate_summaries
from ai.ranker import rank_posts
from bot.state import clear_posts, store_post
from db.storage import mark_seen_batch
from parsers.nitter import fetch_nitter
from parsers.rss import fetch_rss

if TYPE_CHECKING:
    from aiogram import Bot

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


def compute_top_n(total: int, percent: int, min_n: int, max_n: int) -> int:
    if total <= min_n:
        return total
    n = total * percent // 100
    return max(min_n, min(max_n, n))


async def run_pipeline(
    bot: "Bot",
    owner_chat_id: int,
    sources_path: str,
    api_key: str,
    model: str,
    base_url: str,
    top_percent: int,
    top_min: int,
    top_max: int,
    lookback_hours: int,
    tg_client=None,
) -> int:
    sources = load_sources(sources_path)
    all_posts = await collect_all_posts(sources, lookback_hours, tg_client)

    if not all_posts:
        await bot.send_message(owner_chat_id, f"Нет новых постов за последние {lookback_hours} ч.")
        return 0

    logger.info(f"Collected {len(all_posts)} new posts total")

    top_n = compute_top_n(len(all_posts), top_percent, top_min, top_max)
    top_posts = await rank_posts(all_posts, top_n, api_key, model, base_url)

    # Mark ALL collected posts as seen (not just selected)
    await mark_seen_batch([(p.id, p.source) for p in all_posts])

    # Store selected posts for callback access
    clear_posts()
    for p in top_posts:
        store_post(p)

    # Generate summaries in batch
    summaries = await generate_summaries(top_posts, api_key, model, base_url)

    await bot.send_message(
        owner_chat_id,
        f"Отобрано {len(top_posts)} из {len(all_posts)} постов:",
    )

    for i, post in enumerate(top_posts, 1):
        summary = summaries.get(post.id, post.title)
        text = (
            f"[{i}/{len(top_posts)}] • {post.source}\n\n"
            f"{summary}\n\n"
            f'<a href="{post.url}">Источник</a>'
        )
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="📝 Полностью", callback_data=f"full:{post.id}"),
                InlineKeyboardButton(text="👍", callback_data=f"like:{post.id}"),
                InlineKeyboardButton(text="👎", callback_data=f"dislike:{post.id}"),
            ]
        ])
        await bot.send_message(
            owner_chat_id,
            text,
            reply_markup=keyboard,
            disable_web_page_preview=True,
        )
        await asyncio.sleep(0.3)

    return len(top_posts)
