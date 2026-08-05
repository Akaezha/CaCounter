from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.db.food_logs_repo import FoodLogRepository
from app.db.user_profiles_repo import UserProfileRepository
from app.domain import deficit_ledger
from app.llm.gemini_client import GeminiClient
from app.llm.schemas import FoodEstimate
from app.services.nutrition_context import get_remaining_snapshot
from app.logger import get_logger

logger = get_logger(__name__)


@dataclass(slots=True)
class FoodLogResult:
    entry_id: str
    text: str
    ask_overrun_choice: bool


class FoodLogService:
    def __init__(
        self,
        gemini: GeminiClient,
        food_logs: FoodLogRepository,
        user_profiles: UserProfileRepository,
    ) -> None:
        self._gemini = gemini
        self._food_logs = food_logs
        self._user_profiles = user_profiles

    async def process_text(self, *, user_id: int, text: str) -> FoodLogResult:
        estimate = await self._gemini.recognize_food_from_text(user_id=user_id, text=text)
        return await self._save_and_apply_deltas(
            user_id=user_id,
            estimate=estimate,
            input_type="text",
            source_text=text,
            photo_file_id=None,
        )

    async def process_photo(
        self,
        *,
        user_id: int,
        photo_bytes: bytes,
        photo_file_id: str,
        caption: str | None = None,
    ) -> FoodLogResult:
        estimate = await self._gemini.recognize_food_from_image(
            user_id=user_id,
            image_bytes=photo_bytes,
            caption=caption,
        )
        return await self._save_and_apply_deltas(
            user_id=user_id,
            estimate=estimate,
            input_type="photo",
            source_text=caption,
            photo_file_id=photo_file_id,
        )

    async def process_voice(
        self,
        *,
        user_id: int,
        voice_bytes: bytes,
        voice_file_id: str,
    ) -> FoodLogResult:
        estimate = await self._gemini.recognize_food_from_audio(
            user_id=user_id,
            audio_bytes=voice_bytes,
        )
        return await self._save_and_apply_deltas(
            user_id=user_id,
            estimate=estimate,
            input_type="voice",
            source_text=None,
            photo_file_id=voice_file_id,
        )

    async def process_correction(self, *, user_id: int, entry_id: str, text: str) -> str:
        previous_estimate = await self._load_estimate(entry_id)
        estimate = await self._gemini.edit_food_estimate_from_text(
            user_id=user_id, previous_estimate=previous_estimate, correction_text=text
        )
        await self._apply_correction(user_id=user_id, entry_id=entry_id, estimate=estimate, source_text=text)
        return _format_estimate(estimate)

    async def process_correction_voice(
        self, *, user_id: int, entry_id: str, voice_bytes: bytes
    ) -> str:
        previous_estimate = await self._load_estimate(entry_id)
        estimate = await self._gemini.edit_food_estimate_from_audio(
            user_id=user_id, previous_estimate=previous_estimate, audio_bytes=voice_bytes
        )
        await self._apply_correction(user_id=user_id, entry_id=entry_id, estimate=estimate, source_text=None)
        return _format_estimate(estimate)

    async def _load_estimate(self, entry_id: str) -> FoodEstimate:
        entry = await self._food_logs.get_by_id(entry_id)
        if entry is None:
            raise RuntimeError(f"Food log entry not found entry_id={entry_id}")
        return FoodEstimate(
            description=entry.get("description", ""),
            calories=entry.get("calories", 0) or 0,
            protein_g=entry.get("protein_g", 0) or 0,
            fat_g=entry.get("fat_g", 0) or 0,
            carbs_g=entry.get("carbs_g", 0) or 0,
        )

    async def _apply_correction(
        self, *, user_id: int, entry_id: str, estimate: FoodEstimate, source_text: str | None
    ) -> None:
        await self._food_logs.update_entry(
            entry_id,
            description=estimate.description,
            calories=estimate.calories,
            protein_g=estimate.protein_g,
            fat_g=estimate.fat_g,
            carbs_g=estimate.carbs_g,
            source_text=source_text,
        )
        logger.info(f"Food log entry corrected telegram_user_id={user_id} entry_id={entry_id}")

    async def _save_and_apply_deltas(
        self,
        *,
        user_id: int,
        estimate: FoodEstimate,
        input_type: str,
        source_text: str | None,
        photo_file_id: str | None,
    ) -> FoodLogResult:
        entry_id = await self._food_logs.save_entry(
            telegram_user_id=user_id,
            input_type=input_type,
            description=estimate.description,
            calories=estimate.calories,
            protein_g=estimate.protein_g,
            fat_g=estimate.fat_g,
            carbs_g=estimate.carbs_g,
            source_text=source_text,
            photo_file_id=photo_file_id,
        )
        logger.info(f"{input_type.capitalize()} food log processed telegram_user_id={user_id}")

        ask_overrun_choice = await self._handle_overrun_if_any(user_id)

        return FoodLogResult(
            entry_id=entry_id,
            text=_format_estimate(estimate),
            ask_overrun_choice=ask_overrun_choice,
        )

    async def _handle_overrun_if_any(self, user_id: int) -> bool:
        snapshot = await get_remaining_snapshot(user_id, self._user_profiles, self._food_logs)
        if snapshot is None or snapshot.remaining_calories >= 0:
            return False

        profile = snapshot.profile
        if profile.get("pending_overrun_choice"):
            return False

        overrun = deficit_ledger.overrun_kcal(snapshot.remaining_calories)
        active_tasks_count = len(profile.get("active_tasks", []))

        if active_tasks_count >= deficit_ledger.MAX_ACTIVE_TASKS:
            await self._auto_spread_overrun(user_id, overrun)
            return False

        await self._user_profiles.set_pending_overrun_choice(user_id, True)
        logger.info(f"Overrun choice requested telegram_user_id={user_id} overrun={overrun:.0f}")
        return True

    async def _auto_spread_overrun(self, user_id: int, overrun: float) -> None:
        per_day = deficit_ledger.spread_overrun_adjustments(overrun)
        today = datetime.now(UTC).date()
        for offset in range(1, deficit_ledger.OVERRUN_SPREAD_DAYS + 1):
            date_str = (today + timedelta(days=offset)).isoformat()
            await self._user_profiles.add_scheduled_adjustment(
                user_id, date=date_str, delta_kcal=per_day
            )
        logger.info(
            f"Overrun auto-spread telegram_user_id={user_id} overrun={overrun:.0f} "
            f"per_day={per_day:.0f}"
        )


def _format_estimate(estimate: FoodEstimate) -> str:
    return (
        f"<b>{estimate.description}</b>\n\n"
        f"Калории: {estimate.calories:.0f} ккал\n"
        f"Белки: {estimate.protein_g:.0f} г\n"
        f"Жиры: {estimate.fat_g:.0f} г\n"
        f"Углеводы: {estimate.carbs_g:.0f} г"
    )
