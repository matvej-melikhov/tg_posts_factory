import logging
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    InputMediaVideo,
    Message,
)

from ai.generator import generate_preset
from bot.sender import run_pipeline
from bot.state import get_post, get_tg_client
from config.settings import settings
from db.storage import save_feedback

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
        f"Отбор: {settings.top_posts_percent}% ({settings.top_posts_min}–{settings.top_posts_max})\n"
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
        count = await run_pipeline(
            bot=message.bot,
            owner_chat_id=settings.owner_chat_id,
            sources_path=settings.sources_path,
            api_key=settings.openrouter_api_key,
            model=settings.openrouter_model,
            base_url=settings.openrouter_base_url,
            top_percent=settings.top_posts_percent,
            top_min=settings.top_posts_min,
            top_max=settings.top_posts_max,
            lookback_hours=settings.posts_lookback_hours,
            tg_client=get_tg_client(),
        )
        if count:
            await message.answer(f"Готово! Отправил {count} саммари.")
    except Exception as e:
        logger.exception("Pipeline error")
        await message.answer(f"Ошибка: {e}")
    finally:
        _pipeline_running = False


def _resolve_media_input(item):
    """Return (input_file_or_url, type) for a media item."""
    if item.file_path and Path(item.file_path).exists():
        file_data = Path(item.file_path).read_bytes()
        return BufferedInputFile(file_data, filename=Path(item.file_path).name)
    elif item.url:
        return item.url
    return None


async def _send_preset_with_media(
    callback: CallbackQuery,
    post,
    preset: str,
    reply_markup: InlineKeyboardMarkup | None,
) -> None:
    """Send preset with media. Short text goes as photo caption, long text edits in place."""
    media_items = post.media
    CAPTION_LIMIT = 1024

    if not media_items:
        await callback.message.edit_text(
            preset,
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )
        return

    fits_caption = len(preset) <= CAPTION_LIMIT

    if fits_caption:
        # Text fits in caption — delete old msg, send photo+caption in one message
        try:
            await callback.message.delete()
        except Exception:
            pass

        if len(media_items) == 1:
            item = media_items[0]
            media_input = _resolve_media_input(item)
            if media_input:
                send = callback.message.answer_photo if item.type == "photo" else callback.message.answer_video
                await send(media_input, caption=preset, reply_markup=reply_markup)
                return

        # Multiple items — media group with caption on first
        media_group = []
        for i, item in enumerate(media_items):
            media_input = _resolve_media_input(item)
            if not media_input:
                continue
            cap = preset if i == 0 else None
            cls = InputMediaPhoto if item.type == "photo" else InputMediaVideo
            media_group.append(cls(media=media_input, caption=cap))

        if media_group:
            await callback.message.answer_media_group(media_group)
            # Media groups don't support reply_markup — send button after
            if reply_markup:
                await callback.message.answer("⬆️", reply_markup=reply_markup)
            return

        # Fallback if all media failed to resolve
        await callback.message.answer(
            preset, reply_markup=reply_markup, disable_web_page_preview=True
        )
    else:
        # Text too long for caption — edit text in place, then send media after
        await callback.message.edit_text(
            preset,
            reply_markup=reply_markup,
            disable_web_page_preview=True,
        )
        # Send media right after the preset text
        for item in media_items:
            media_input = _resolve_media_input(item)
            if not media_input:
                continue
            try:
                send = callback.message.answer_photo if item.type == "photo" else callback.message.answer_video
                await send(media_input)
            except Exception as e:
                logger.warning(f"Failed to send media {item.type}: {e}")


@router.callback_query(F.data.startswith("full:"))
async def cb_full_preset(callback: CallbackQuery) -> None:
    if callback.from_user and callback.from_user.id != settings.owner_chat_id:
        await callback.answer("Нет доступа")
        return

    post_id = callback.data[5:]
    post = get_post(post_id)

    if not post:
        await callback.answer("Пост не найден (возможно, бот перезапускался)")
        return

    await callback.answer("Генерирую полный пресет...")

    # Save as like (full generation = interested)
    await save_feedback(post.title, post.source, "like")

    try:
        preset = await generate_preset(
            post=post,
            references_path=settings.references_path,
            api_key=settings.openrouter_api_key,
            model=settings.openrouter_model,
            base_url=settings.openrouter_base_url,
        )

        rephrase_kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Перефразировать", callback_data=f"reph:{post_id}")]
        ])
        await _send_preset_with_media(callback, post, preset, rephrase_kb)

    except Exception as e:
        logger.exception("Full preset generation error")
        await callback.message.answer(f"Ошибка генерации: {e}")


@router.callback_query(F.data.startswith("reph:"))
async def cb_rephrase(callback: CallbackQuery) -> None:
    if callback.from_user and callback.from_user.id != settings.owner_chat_id:
        await callback.answer("Нет доступа")
        return

    post_id = callback.data[5:]
    post = get_post(post_id)

    if not post:
        await callback.answer("Пост не найден")
        return

    await callback.answer("Перефразирую...")

    try:
        preset = await generate_preset(
            post=post,
            references_path=settings.references_path,
            api_key=settings.openrouter_api_key,
            model=settings.openrouter_model,
            base_url=settings.openrouter_base_url,
        )

        rephrase_kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Перефразировать", callback_data=f"reph:{post_id}")]
        ])

        if callback.message.photo or callback.message.video:
            # Current message is photo with caption — edit caption if fits
            if len(preset) <= 1024:
                await callback.message.edit_caption(
                    caption=preset,
                    reply_markup=rephrase_kb,
                )
            else:
                # Caption too short — delete photo msg, send as text + media after
                try:
                    await callback.message.delete()
                except Exception:
                    pass
                await callback.message.answer(
                    preset, reply_markup=rephrase_kb, disable_web_page_preview=True
                )
                for item in post.media:
                    media_input = _resolve_media_input(item)
                    if not media_input:
                        continue
                    try:
                        send = callback.message.answer_photo if item.type == "photo" else callback.message.answer_video
                        await send(media_input)
                    except Exception as e:
                        logger.warning(f"Failed to send media {item.type}: {e}")
        else:
            await callback.message.edit_text(
                preset,
                reply_markup=rephrase_kb,
                disable_web_page_preview=True,
            )

    except Exception as e:
        logger.exception("Rephrase error")
        await callback.message.answer(f"Ошибка: {e}")


@router.callback_query(F.data.startswith("like:"))
async def cb_like(callback: CallbackQuery) -> None:
    if callback.from_user and callback.from_user.id != settings.owner_chat_id:
        await callback.answer("Нет доступа")
        return

    post_id = callback.data[5:]
    post = get_post(post_id)

    if not post:
        await callback.answer("Пост не найден")
        return

    await save_feedback(post.title, post.source, "like")

    # Add 👍 to the message text and remove buttons
    current_text = callback.message.text or callback.message.html_text or ""
    await callback.message.edit_text(
        current_text + "\n\n👍",
        reply_markup=None,
        disable_web_page_preview=True,
    )
    await callback.answer("👍 Отмечено")


@router.callback_query(F.data.startswith("dislike:"))
async def cb_dislike(callback: CallbackQuery) -> None:
    if callback.from_user and callback.from_user.id != settings.owner_chat_id:
        await callback.answer("Нет доступа")
        return

    post_id = callback.data[8:]
    post = get_post(post_id)

    if not post:
        await callback.answer("Пост не найден")
        return

    await save_feedback(post.title, post.source, "dislike")

    # Mark with 👎 and remove buttons, then delete
    try:
        current_text = callback.message.text or callback.message.html_text or ""
        await callback.message.edit_text(
            current_text + "\n\n👎",
            reply_markup=None,
            disable_web_page_preview=True,
        )
    except Exception:
        pass
    await callback.answer("👎 Отмечено")
