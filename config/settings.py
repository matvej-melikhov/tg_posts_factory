from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Telegram Bot
    bot_token: str
    owner_chat_id: int

    # OpenRouter
    openrouter_api_key: str
    openrouter_model: str = "qwen/qwen3-235b-a22b-2507"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"

    # Telethon
    tg_api_id: int
    tg_api_hash: str
    tg_session_string: str = ""

    # Pipeline settings
    schedule_hours: int = Field(default=6)
    top_posts_percent: int = Field(default=20)
    top_posts_min: int = Field(default=10)
    top_posts_max: int = Field(default=50)
    posts_lookback_hours: int = Field(default=24)

    # Paths
    sources_path: str = "config/sources.yaml"
    references_path: str = "references.md"
    db_path: str = "data/bot.db"


settings = Settings()
