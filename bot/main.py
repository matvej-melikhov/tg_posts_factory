import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from bot.handlers import router
from bot.scheduler import setup_scheduler
from bot.sender import run_pipeline
from config.settings import settings
from db.storage import init_db, set_db_path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

_tg_client = None


def get_tg_client():
    return _tg_client


async def scheduled_pipeline(bot: Bot) -> None:
    try:
        await run_pipeline(
            bot=bot,
            owner_chat_id=settings.owner_chat_id,
            sources_path=settings.sources_path,
            references_path=settings.references_path,
            api_key=settings.openrouter_api_key,
            model=settings.openrouter_model,
            base_url=settings.openrouter_base_url,
            top_n=settings.top_posts_count,
            lookback_hours=settings.posts_lookback_hours,
            tg_client=_tg_client,
        )
    except Exception:
        logger.exception("Scheduled pipeline failed")


async def main() -> None:
    global _tg_client

    set_db_path(settings.db_path)
    await init_db()

    # Init Telethon client if session provided
    if settings.tg_session_string:
        from parsers.telegram import get_client
        _tg_client = get_client(settings.tg_api_id, settings.tg_api_hash, settings.tg_session_string)
        await _tg_client.connect()
        logger.info("Telethon client connected")

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(router)

    scheduler = setup_scheduler(
        pipeline_fn=lambda: asyncio.create_task(scheduled_pipeline(bot)),
        hours=settings.schedule_hours,
    )
    scheduler.start()
    logger.info(f"Scheduler started (every {settings.schedule_hours}h)")

    try:
        await dp.start_polling(bot, allowed_updates=["message"])
    finally:
        scheduler.shutdown()
        if _tg_client:
            await _tg_client.disconnect()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
