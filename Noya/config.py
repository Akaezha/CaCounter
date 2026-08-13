from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class NoyaSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="NOYA__",
        case_sensitive=False,
        extra="ignore",
    )

    bot_token: str
    allowed_chat_id: int
    polling_timeout: int = 30

    noya_base_url: str = "https://noya-ai.ru"
    # Noya Management API key is per-client (per business) and is supplied by the
    # user in the chat dialog, not stored here.

    openai_key_shared: str
    openai_key_private: str

    log_bot_token: str = ""
    log_chat_id: int = 0

    gdrive_oauth_client_secret_path: str = ""
    gdrive_oauth_token_path: str = ""
    gdrive_parent_folder_id: str = ""

    redis_key_prefix: str = "noya"
    mongo_collection: str = "noya_workflows"

    scrape_max_pages: int = 60
    scrape_max_depth: int = 2
    scrape_timeout_seconds: int = 120


@lru_cache
def get_noya_settings() -> NoyaSettings:
    return NoyaSettings()
