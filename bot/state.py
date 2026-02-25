from parsers.models import Post

_tg_client = None
_pending_posts: dict[str, Post] = {}


def get_tg_client():
    return _tg_client


def set_tg_client(client) -> None:
    global _tg_client
    _tg_client = client


def store_post(post: Post) -> None:
    _pending_posts[post.id] = post


def get_post(post_id: str) -> Post | None:
    return _pending_posts.get(post_id)


def clear_posts() -> None:
    _pending_posts.clear()
