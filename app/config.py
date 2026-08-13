from functools import lru_cache

from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class GeminiConfig(BaseModel):
    api_keys: str = Field(min_length=1)
    model: str = "gemini-3.5-flash"

    @field_validator("api_keys")
    @classmethod
    def normalize_api_keys(cls, value: str) -> str:
        return value.strip()

    @property
    def api_keys_list(self) -> list[str]:
        return [key.strip() for key in self.api_keys.split(",") if key.strip()]


class MongoConfig(BaseModel):
    uri: str = "mongodb://cacounter_base:27017"
    db: str = "normeat"


class RedisConfig(BaseModel):
    uri: str = "redis://cacounter_cache:6379/0"
    key_prefix: str = "normeat"


class LimitsConfig(BaseModel):
    max_image_bytes: int = 10 * 1024 * 1024
    max_text_length: int = 4000


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        case_sensitive=False,
        extra="ignore",
    )

    log_level: str = "INFO"
    food_bot_disabled: bool = False
    gemini: GeminiConfig
    mongo: MongoConfig = MongoConfig()
    redis: RedisConfig = RedisConfig()
    limits: LimitsConfig = LimitsConfig()


@lru_cache
def get_app_settings() -> AppSettings:
    return AppSettings()
