from dataclasses import dataclass

from app.config import AppSettings


@dataclass(slots=True)
class GeminiClientConfig:
    api_keys: list[str]
    model: str


def make_gemini_config(settings: AppSettings) -> GeminiClientConfig:
    return GeminiClientConfig(
        api_keys=settings.gemini.api_keys_list,
        model=settings.gemini.model,
    )
