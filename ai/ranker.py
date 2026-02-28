import json
import logging

import httpx

from db.storage import get_recent_feedback
from parsers.models import Post

logger = logging.getLogger(__name__)

RANK_PROMPT = """Ты — редактор Telegram-канала об AI/ML. Тебе дан список постов/новостей.
Выбери {top_n} самых интересных из них по следующим приоритетам:

ПРИОРИТЕТ 1 (высший): NLP и LLM — новые модели, бенчмарки, интересные выводы об LLM,
популярные/понятные темы (например, выход новой крутой LLM, исследования о способностях
или ограничениях LLM, практические инструменты на базе LLM). Это самое важное.

ПРИОРИТЕТ 2: Общие темы ML и Data Science — аналитика, MLOps, рекомендательные системы,
NER, генеративные модели, новости индустрии. НО НЕ Computer Vision — CV-темы не интересны.

ПРИОРИТЕТ 3 (редко): Научные статьи — только если исследование действительно революционное
и его можно объяснить простым языком. Обычные академические работы пропускай.

ЖЁСТКИЙ ФИЛЬТР — полностью исключай следующие посты:

1) РЕКЛАМА: промо других Telegram-каналов, ботов, платных курсов, сервисов/платформ
   с доступом к LLM (ChatGPT-обёртки, боты с нейросетями и т.п.), реферальные ссылки,
   промокоды, «специальное предложение», партнёрские интеграции. Если пост содержит
   призыв подписаться на другой канал или купить что-то — это реклама, убирай.
   Исключение: искренние авторские обзоры и рекомендации (личный опыт, без промокодов).

2) НЕ ПО ТЕМЕ: посты, не связанные с AI, ML, Data Science или Python/программированием.
   Это включает: вакансии, мемы без содержания, личные новости авторов, маркетинг,
   крипто, финансы, геополитику и прочее, не относящееся к AI/ML/Python.

3) ДУБЛИКАТЫ: если несколько постов из разных источников рассказывают об одном и том же
   событии/новости — оставь только один, наиболее информативный и качественный.
   Остальные дубли исключи.
{feedback_section}
Верни ТОЛЬКО JSON-массив с ID выбранных постов в порядке от самого интересного к наименее
интересному, без пояснений. Пример: ["id1", "id2", "id3"]

Список постов:
{posts_text}"""

FEEDBACK_HEADER = """
Ниже — обратная связь от автора канала по предыдущим постам.
Учитывай эти предпочтения при отборе (выбирай похожие на liked, избегай похожих на disliked):
{feedback_lines}
"""


def _format_feedback(feedback: list[dict]) -> str:
    if not feedback:
        return ""
    lines = []
    for fb in feedback:
        icon = "👍" if fb["reaction"] == "like" else "👎"
        lines.append(f"  {icon} [{fb['source']}] {fb['title']}")
    return FEEDBACK_HEADER.format(feedback_lines="\n".join(lines))


async def rank_posts(
    posts: list[Post],
    top_n: int,
    api_key: str,
    model: str,
    base_url: str,
) -> list[Post]:
    if len(posts) <= top_n:
        return posts

    posts_text = "\n\n".join(
        f'ID: {p.id}\nЗаголовок: {p.title}\nТекст: {p.text[:300]}'
        for p in posts
    )

    feedback = await get_recent_feedback(limit=50)
    feedback_section = _format_feedback(feedback)

    prompt = RANK_PROMPT.format(
        top_n=top_n,
        posts_text=posts_text,
        feedback_section=feedback_section,
    )

    try:
        data = None
        for attempt in range(3):
            try:
                async with httpx.AsyncClient(timeout=120) as client:
                    response = await client.post(
                        f"{base_url}/chat/completions",
                        headers={
                            "Authorization": f"Bearer {api_key}",
                            "Content-Type": "application/json",
                        },
                        json={
                            "model": model,
                            "messages": [{"role": "user", "content": prompt}],
                            "temperature": 0.3,
                        },
                    )
                    response.raise_for_status()
                    data = response.json()
                    break
            except (httpx.TransportError, httpx.HTTPStatusError) as e:
                logger.warning(f"Ranker attempt {attempt + 1}/3 failed: {e}")
                if attempt == 2:
                    raise

        content = data["choices"][0]["message"]["content"].strip()

        start = content.find("[")
        end = content.rfind("]") + 1
        if start == -1 or end == 0:
            logger.warning("Ranker: could not parse response, returning first N posts")
            return posts[:top_n]

        selected_ids = json.loads(content[start:end])
        id_to_post = {p.id: p for p in posts}
        ranked = [id_to_post[pid] for pid in selected_ids if pid in id_to_post]

        if not ranked:
            logger.warning("Ranker: no valid IDs returned, using fallback")
            return posts[:top_n]

        return ranked[:top_n]

    except Exception as e:
        logger.error(f"Ranker error: {e}")
        return posts[:top_n]
