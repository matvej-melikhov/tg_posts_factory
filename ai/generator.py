import json
import logging
import re
from pathlib import Path

import httpx

from parsers.models import Post

logger = logging.getLogger(__name__)

# Tags allowed by Telegram Bot API HTML parse mode
_ALLOWED_TAGS = {"b", "strong", "i", "em", "u", "ins", "s", "strike", "del",
                 "span", "tg-spoiler", "a", "tg-emoji", "code", "pre"}
# Tags that may carry attributes (href, class, etc.)
_TAGS_WITH_ATTRS = {"a", "span", "tg-emoji", "code"}


def _sanitize_html(text: str) -> str:
    """Fix broken HTML so Telegram can parse it.

    - Remove tags not allowed by Telegram
    - Close unclosed tags
    - Remove orphan closing tags
    """
    # Find all tags in text
    tag_pattern = re.compile(r'<(/?)(\w[\w-]*)((?:\s+[^>]*)?)(/?)>')
    result = []
    open_stack: list[str] = []
    last_end = 0

    for m in tag_pattern.finditer(text):
        result.append(text[last_end:m.start()])
        last_end = m.end()

        is_closing = m.group(1) == "/"
        tag_name = m.group(2).lower()
        attrs = m.group(3)
        self_closing = m.group(4) == "/"

        if tag_name not in _ALLOWED_TAGS:
            # Strip disallowed tag entirely
            continue

        if self_closing:
            result.append(m.group(0))
        elif is_closing:
            if tag_name in open_stack:
                # Close everything up to and including this tag
                while open_stack and open_stack[-1] != tag_name:
                    result.append(f"</{open_stack.pop()}>")
                if open_stack:
                    open_stack.pop()
                result.append(f"</{tag_name}>")
            # else: orphan closing tag — skip it
        else:
            open_stack.append(tag_name)
            if tag_name in _TAGS_WITH_ATTRS:
                result.append(f"<{tag_name}{attrs}>")
            else:
                result.append(f"<{tag_name}>")

    result.append(text[last_end:])

    # Close any remaining open tags
    while open_stack:
        result.append(f"</{open_stack.pop()}>")

    return "".join(result)

SUMMARY_PROMPT = """Тебе дан список постов/новостей. Для каждого поста напиши краткое саммари
в 1-2 предложения на русском языке. Саммари должно передать суть поста и заинтересовать читателя.

Верни ТОЛЬКО JSON-объект в формате {{"id": "саммари"}}, без пояснений.

Посты:
{posts_text}"""

GENERATE_PROMPT = """Ты — автор Telegram-канала об AI и ML.

Ниже — примеры твоих постов (стиль, тон, подача):
---
{references}
---

Перефразируй новость ниже в пост для Telegram-канала. Требования:
- На русском языке
- Полностью сохрани исходный смысл и все ключевые факты — ничего не выдумывай
- Если оригинал на русском — особенно внимательно сохраняй смысл при перефразировании
- Стиль: в меру формальный, в меру разговорный (как в примерах выше)
- Можешь использовать эмодзи, если это уместно, но не перебарщивай
- Чёткая структура: абзацы, пункты списков если нужно
- Длина: 100–300 слов
- Без хэштегов
- НЕ используй markdown-форматирование (**жирный**, *курсив*, __подчёркивание__ и т.п.)
- Ссылки оформляй ТОЛЬКО в HTML-формате: <a href="URL">текст ссылки</a>
- В конце добавь ссылку на источник: <a href="{url}">Источник</a>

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
            lines = [l for l in content.splitlines() if not l.strip().startswith("<!--")]
            _references_cache = "\n".join(lines).strip()
        except FileNotFoundError:
            logger.warning(f"references.md not found at {path}")
            _references_cache = ""
    return _references_cache


async def _call_llm(prompt: str, api_key: str, model: str, base_url: str, temperature: float = 0.7, timeout: int = 120) -> str:
    for attempt in range(3):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.post(
                    f"{base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": temperature,
                    },
                )
                response.raise_for_status()
                data = response.json()
            return data["choices"][0]["message"]["content"].strip()
        except (httpx.TransportError, httpx.HTTPStatusError) as e:
            logger.warning(f"LLM call attempt {attempt + 1}/3 failed: {e}")
            if attempt == 2:
                raise


async def generate_summaries(
    posts: list[Post],
    api_key: str,
    model: str,
    base_url: str,
) -> dict[str, str]:
    posts_text = "\n\n".join(
        f'ID: {p.id}\nЗаголовок: {p.title}\nТекст: {p.text[:300]}'
        for p in posts
    )

    prompt = SUMMARY_PROMPT.format(posts_text=posts_text)

    try:
        content = await _call_llm(prompt, api_key, model, base_url, temperature=0.4)

        start = content.find("{")
        end = content.rfind("}") + 1
        if start == -1 or end == 0:
            logger.warning("Summaries: could not parse JSON response")
            return {p.id: p.title for p in posts}

        summaries = json.loads(content[start:end])
        # Ensure all posts have a summary
        for p in posts:
            if p.id not in summaries:
                summaries[p.id] = p.title

        return summaries

    except Exception as e:
        logger.error(f"Summaries error: {e}")
        return {p.id: p.title for p in posts}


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
        text=post.text[:1000],
        url=post.url,
    )

    try:
        raw = await _call_llm(prompt, api_key, model, base_url, temperature=0.7)
        return _sanitize_html(raw)
    except Exception as e:
        logger.error(f"Generator error for [{post.title}]: {e}")
        return f'📌 {post.title}\n\n{post.text[:300]}...\n\n<a href="{post.url}">Источник</a>'
