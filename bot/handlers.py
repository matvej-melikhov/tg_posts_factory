import logging

from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message

from bot.sender import run_pipeline
from config.settings import settings

logger = logging.getLogger(__name__)
router = Router()

_pipeline_running = False


@router.message(Command("start"))
async def cmd_start(message: Message) -> None:
    if message.from_user and message.from_user.id != settings.owner_chat_id:
        return
    await message.answer(
        "Привет! Я слежу за ML-новостями и готовлю пресеты постов.\n\n"
        "Команды:\n"
        "/run — запустить сбор прямо сейчас\n"
        "/status — показать настройки"
    )


@router.message(Command("status"))
async def cmd_status(message: Message) -> None:
    if message.from_user and message.from_user.id != settings.owner_chat_id:
        return
    await message.answer(
        f"Расписание: каждые {settings.schedule_hours} ч.\n"
        f"Топ постов: {settings.top_posts_count}\n"
        f"Окно: последние {settings.posts_lookback_hours} ч.\n"
        f"Модель: {settings.openrouter_model}"
    )


@router.message(Command("run"))
async def cmd_run(message: Message) -> None:
    global _pipeline_running
    if message.from_user and message.from_user.id != settings.owner_chat_id:
        return

    if _pipeline_running:
        await message.answer("Уже выполняется, подожди...")
        return

    _pipeline_running = True
    await message.answer("Запускаю сбор новостей...")

    try:
        from bot.main import get_tg_client
        count = await run_pipeline(
            bot=message.bot,
            owner_chat_id=settings.owner_chat_id,
            sources_path=settings.sources_path,
            references_path=settings.references_path,
            api_key=settings.openrouter_api_key,
            model=settings.openrouter_model,
            base_url=settings.openrouter_base_url,
            top_n=settings.top_posts_count,
            lookback_hours=settings.posts_lookback_hours,
            tg_client=get_tg_client(),
        )
        if count:
            await message.answer(f"Готово! Отправил {count} пресетов.")
    except Exception as e:
        logger.exception("Pipeline error")
        await message.answer(f"Ошибка: {e}")
    finally:
        _pipeline_running = False
