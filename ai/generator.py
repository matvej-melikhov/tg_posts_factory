import logging
from pathlib import Path

import httpx

from parsers.models import Post

logger = logging.getLogger(__name__)

GENERATE_PROMPT = """Ты — контент-менеджер Telegram-канала об ML и AI.

Ниже — примеры постов автора (его стиль, тон, подача):
---
{references}
---

Теперь напиши пост для Telegram-канала на основе следующей новости.
Требования:
- Строго на русском языке
- Лаконично, без воды и шаблонных фраз
- Сохрани характерный стиль автора из примеров
- Длина: 100–250 слов
- Без хэштегов
- В конце добавь ссылку: {url}

Новость:
Заголовок: {title}
Текст: {text}

Напиши ТОЛЬКО текст поста, без пояснений."""

_references_cache: str | None = None


def load_references(path: str) -> str:
    global _references_cache
    if _references_cache is None:
        try:
            content = Path(path).read_text(encoding="utf-8")
            # Remove comment lines and metadata
            lines = [l for l in content.splitlines() if not l.strip().startswith("<!--")]
            _references_cache = "\n".join(lines).strip()
        except FileNotFoundError:
            logger.warning(f"references.md not found at {path}")
            _references_cache = ""
    return _references_cache


async def generate_preset(
    post: Post,
    references_path: str,
    api_key: str,
    model: str,
    base_url: str,
) -> str:
    references = load_references(references_path)

    prompt = GENERATE_PROMPT.format(
        references=references or "(примеры не указаны)",
        title=post.title,
        text=post.text[:600],
        url=post.url,
    )

    try:
        async with httpx.AsyncClient(timeout=90) as client:
            response = await client.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                },
            )
            response.raise_for_status()
            data = response.json()

        return data["choices"][0]["message"]["content"].strip()

    except Exception as e:
        logger.error(f"Generator error for [{post.title}]: {e}")
        # Fallback: return raw info
        return f"📌 {post.title}\n\n{post.text[:300]}...\n\n{post.url}"
