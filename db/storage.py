import aiosqlite
from datetime import datetime, timedelta, timezone
from pathlib import Path


_db_path: str = "data/bot.db"


def set_db_path(path: str) -> None:
    global _db_path
    _db_path = path


async def init_db() -> None:
    Path(_db_path).parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(_db_path) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS seen_posts (
                id TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                seen_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)
        await db.commit()


async def is_seen(post_id: str) -> bool:
    async with aiosqlite.connect(_db_path) as db:
        async with db.execute(
            "SELECT 1 FROM seen_posts WHERE id = ?", (post_id,)
        ) as cursor:
            return await cursor.fetchone() is not None


async def mark_seen(post_id: str, source: str) -> None:
    async with aiosqlite.connect(_db_path) as db:
        await db.execute(
            "INSERT OR IGNORE INTO seen_posts (id, source, seen_at) VALUES (?, ?, ?)",
            (post_id, source, datetime.now(timezone.utc).isoformat()),
        )
        await db.commit()


async def mark_seen_batch(posts: list[tuple[str, str]]) -> None:
    """Mark multiple posts as seen. posts = [(post_id, source), ...]"""
    async with aiosqlite.connect(_db_path) as db:
        now = datetime.now(timezone.utc).isoformat()
        await db.executemany(
            "INSERT OR IGNORE INTO seen_posts (id, source, seen_at) VALUES (?, ?, ?)",
            [(post_id, source, now) for post_id, source in posts],
        )
        await db.commit()


async def cleanup_old(days: int = 30) -> None:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    async with aiosqlite.connect(_db_path) as db:
        await db.execute(
            "DELETE FROM seen_posts WHERE seen_at < ?", (cutoff,)
        )
        await db.commit()
