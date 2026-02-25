import json
import logging

import httpx

from parsers.models import Post

logger = logging.getLogger(__name__)

RANK_PROMPT = """Ты — эксперт в области машинного обучения. Тебе дан список постов/новостей.
Выбери {top_n} самых интересных и важных для ML-аудитории (новые модели, прорывные исследования, важные релизы, практические инсайты).

Верни ТОЛЬКО JSON-массив с ID выбранных постов, без пояснений. Пример: ["id1", "id2", "id3"]

Список постов:
{posts_text}"""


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

    prompt = RANK_PROMPT.format(top_n=top_n, posts_text=posts_text)

    try:
        async with httpx.AsyncClient(timeout=60) as client:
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

        content = data["choices"][0]["message"]["content"].strip()

        # Extract JSON array from response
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
