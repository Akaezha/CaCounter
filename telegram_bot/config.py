from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator


class BotSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="TELEGRAM__",
        case_sensitive=False,
        extra="ignore",
    )

    bot_token: str = Field(min_length=1)
    allowed_user_ids: str = ""
    polling_timeout: int = Field(default=30, ge=1, le=120)

    @field_validator("bot_token")
    @classmethod
    def normalize_bot_token(cls, value: str) -> str:
        return value.strip()

    @field_validator("allowed_user_ids")
    @classmethod
    def validate_allowed_user_ids(cls, value: str) -> str:
        try:
            for item in value.split(","):
                if item.strip():
                    int(item.strip())
        except ValueError as exc:
            raise ValueError(
                "TELEGRAM__ALLOWED_USER_IDS must be a comma-separated list of integers"
            ) from exc
        return value

    @property
    def allowed_user_ids_set(self) -> frozenset[int]:
        return frozenset(
            int(item.strip())
            for item in self.allowed_user_ids.split(",")
            if item.strip()
        )


@lru_cache
def get_bot_settings() -> BotSettings:
    return BotSettings()
