from datetime import UTC, datetime

from app.cache.redis_cache import RedisCache
from app.db.food_logs_repo import FoodLogRepository
from app.db.user_profiles_repo import UserProfileRepository
from app.llm.gemini_client import GeminiClient
from app.services.llm_cache import cached_llm_call, make_cache_key
from app.services.nutrition_context import get_remaining_snapshot
from app.logger import get_logger

logger = get_logger(__name__)

NOT_FILLED_MESSAGE = "Сначала заполните «Мои данные» — иначе не получится подобрать рецепт под вашу норму."


class CoachService:
    def __init__(
        self,
        gemini: GeminiClient,
        food_logs: FoodLogRepository,
        user_profiles: UserProfileRepository,
        cache: RedisCache,
    ) -> None:
        self._gemini = gemini
        self._food_logs = food_logs
        self._user_profiles = user_profiles
        self._cache = cache

    async def list_ingredients_from_photo(self, *, user_id: int, photo_bytes: bytes) -> str:
        return await self._gemini.list_ingredients_from_image(
            user_id=user_id, image_bytes=photo_bytes
        )

    async def list_ingredients_from_voice(self, *, user_id: int, voice_bytes: bytes) -> str:
        return await self._gemini.list_ingredients_from_audio(
            user_id=user_id, audio_bytes=voice_bytes
        )

    async def list_ingredients_from_video(self, *, user_id: int, video_bytes: bytes) -> str:
        return await self._gemini.list_ingredients_from_video(
            user_id=user_id, video_bytes=video_bytes
        )

    async def suggest_recipes(self, *, user_id: int, ingredients_text: str) -> str:
        snapshot = await get_remaining_snapshot(user_id, self._user_profiles, self._food_logs)
        if snapshot is None:
            return NOT_FILLED_MESSAGE

        week_summary = await self._food_logs.get_week_summary(user_id)
        week_entries = [
            {
                "description": entry.get("description"),
                "calories": entry.get("calories"),
                "protein_g": entry.get("protein_g"),
                "fat_g": entry.get("fat_g"),
                "carbs_g": entry.get("carbs_g"),
            }
            for entry in week_summary["entries"]
        ]
        remaining = {
            "calories": round(snapshot.remaining_calories),
            "protein_g": round(snapshot.remaining_protein_g),
            "fat_g": round(snapshot.remaining_fat_g),
            "carbs_g": round(snapshot.remaining_carbs_g),
        }

        day_summary = await self._food_logs.get_day_summary(user_id)
        meals_logged_today = day_summary["entries_count"]

        today = datetime.now(UTC).date().isoformat()
        cache_key = make_cache_key(
            "recipes", str(user_id), ingredients_text.strip().lower(), today, str(meals_logged_today)
        )

        async def compute() -> str:
            return await self._gemini.suggest_recipes(
                user_id=user_id,
                ingredients_text=ingredients_text,
                week_summary={"entries": week_entries},
                remaining=remaining,
                meals_logged_today=meals_logged_today,
            )

        answer = await cached_llm_call(self._cache, key=cache_key, compute=compute)
        logger.info(f"Coach recipe suggestions ready telegram_user_id={user_id}")
        return answer
