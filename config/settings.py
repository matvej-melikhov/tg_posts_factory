from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Telegram Bot
    bot_token: str
    owner_chat_id: int

    # OpenRouter
    openrouter_api_key: str
    openrouter_model: str = "deepseek/deepseek-chat"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"

    # Telethon
    tg_api_id: int
    tg_api_hash: str
    tg_session_string: str = ""

    # Pipeline settings
    schedule_hours: int = Field(default=6)
    top_posts_count: int = Field(default=5)
    posts_lookback_hours: int = Field(default=24)

    # Paths
    sources_path: str = "config/sources.yaml"
    references_path: str = "references.md"
    db_path: str = "data/bot.db"


settings = Settings()
