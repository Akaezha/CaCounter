import json
import random

from google import genai
from google.genai import types

from app.domain.activity_catalog import ACTIVITY_CANDIDATES
from app.llm.configs import GeminiClientConfig
from app.llm.prompts.activity_tasks import ACTIVITY_TASKS_PROMPT
from app.llm.prompts.coach import COACH_PROMPT
from app.llm.prompts.deficit_advisor import DEFICIT_ADVISOR_PROMPT
from app.llm.prompts.food_edit import FOOD_EDIT_AUDIO_FALLBACK, FOOD_EDIT_PROMPT
from app.llm.prompts.food_recognition import (
    FOOD_RECOGNITION_AUDIO_FALLBACK,
    FOOD_RECOGNITION_IMAGE_FALLBACK,
    FOOD_RECOGNITION_PROMPT,
)
from app.llm.prompts.ingredient_recognition import (
    INGREDIENT_RECOGNITION_AUDIO_FALLBACK,
    INGREDIENT_RECOGNITION_IMAGE_FALLBACK,
    INGREDIENT_RECOGNITION_PROMPT,
    INGREDIENT_RECOGNITION_VIDEO_FALLBACK,
)
from app.llm.prompts.recipe_suggestions import RECIPE_SUGGESTIONS_PROMPT
from app.llm.prompts.weekly_analysis import WEEKLY_ANALYSIS_PROMPT
from app.llm.schemas import (
    ActivityTask,
    FoodEstimate,
    PlanOption,
    parse_activity_tasks,
    parse_food_estimate,
    parse_plan_options,
)
from app.logger import get_logger

logger = get_logger(__name__)


class GeminiClient:
    def __init__(self, config: GeminiClientConfig) -> None:
        if not config.api_keys:
            raise ValueError("Gemini client requires at least one API key")
        self._api_keys = config.api_keys
        self._model = config.model

    async def _generate_with_key_rotation(
        self,
        *,
        user_id: int,
        media_bytes: bytes,
        mime_type: str,
        prompt_text: str,
        system_instruction: str = FOOD_RECOGNITION_PROMPT,
    ) -> str:
        last_error: Exception | None = None
        for key_index, api_key in enumerate(self._api_keys):
            logger.info(
                f"Calling Gemini key #{key_index + 1}/{len(self._api_keys)} "
                f"telegram_user_id={user_id}"
            )
            try:
                client = genai.Client(api_key=api_key)
                response = await client.aio.models.generate_content(
                    model=self._model,
                    contents=[
                        types.Part.from_bytes(data=media_bytes, mime_type=mime_type),
                        prompt_text,
                    ],
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                    ),
                )
                raw_text = (response.text or "").strip()
                if not raw_text:
                    raise RuntimeError("Gemini returned an empty response")

                logger.info(
                    f"Gemini request succeeded telegram_user_id={user_id} key_index={key_index + 1}"
                )
                return raw_text
            except Exception as exc:
                last_error = exc
                logger.warning(
                    f"Gemini key #{key_index + 1}/{len(self._api_keys)} failed "
                    f"telegram_user_id={user_id}: {exc}"
                )

        logger.error(f"All Gemini keys failed telegram_user_id={user_id}")
        raise last_error or RuntimeError("Gemini request failed")

    async def _generate_text_with_key_rotation(
        self, *, user_id: int, tag: str, system_instruction: str, prompt_text: str
    ) -> str:
        logger.info(
            f"Gemini text request tag={tag} telegram_user_id={user_id} prompt_text={prompt_text!r}"
        )
        last_error: Exception | None = None
        for key_index, api_key in enumerate(self._api_keys):
            logger.info(
                f"Calling Gemini key #{key_index + 1}/{len(self._api_keys)} "
                f"tag={tag} telegram_user_id={user_id}"
            )
            try:
                client = genai.Client(api_key=api_key)
                response = await client.aio.models.generate_content(
                    model=self._model,
                    contents=[prompt_text],
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                    ),
                )
                raw_text = (response.text or "").strip()
                if not raw_text:
                    raise RuntimeError("Gemini returned an empty response")

                logger.info(
                    f"Gemini text response tag={tag} telegram_user_id={user_id} "
                    f"key_index={key_index + 1} raw_response={raw_text!r}"
                )
                return raw_text
            except Exception as exc:
                last_error = exc
                logger.warning(
                    f"Gemini key #{key_index + 1}/{len(self._api_keys)} failed "
                    f"tag={tag} telegram_user_id={user_id}: {exc}"
                )

        logger.error(f"All Gemini keys failed tag={tag} telegram_user_id={user_id}")
        raise last_error or RuntimeError("Gemini request failed")

    async def recognize_food_from_text(self, *, user_id: int, text: str) -> FoodEstimate:
        raw_text = await self._generate_text_with_key_rotation(
            user_id=user_id,
            tag="food_recognition_text",
            system_instruction=FOOD_RECOGNITION_PROMPT,
            prompt_text=text,
        )
        estimate = parse_food_estimate(raw_text)
        logger.info(
            f"Gemini food recognition (text) completed telegram_user_id={user_id} "
            f"calories={estimate.calories}"
        )
        return estimate

    async def edit_food_estimate_from_text(
        self, *, user_id: int, previous_estimate: FoodEstimate, correction_text: str
    ) -> FoodEstimate:
        payload = json.dumps(
            {
                "previous_estimate": {
                    "description": previous_estimate.description,
                    "calories": previous_estimate.calories,
                    "protein_g": previous_estimate.protein_g,
                    "fat_g": previous_estimate.fat_g,
                    "carbs_g": previous_estimate.carbs_g,
                },
                "correction": correction_text,
            },
            ensure_ascii=False,
        )
        raw_text = await self._generate_text_with_key_rotation(
            user_id=user_id,
            tag="food_edit_text",
            system_instruction=FOOD_EDIT_PROMPT,
            prompt_text=payload,
        )
        estimate = parse_food_estimate(raw_text)
        logger.info(
            f"Gemini food edit (text) completed telegram_user_id={user_id} "
            f"calories={estimate.calories}"
        )
        return estimate

    async def edit_food_estimate_from_audio(
        self,
        *,
        user_id: int,
        previous_estimate: FoodEstimate,
        audio_bytes: bytes,
        audio_mime_type: str = "audio/ogg",
    ) -> FoodEstimate:
        previous_json = json.dumps(
            {
                "description": previous_estimate.description,
                "calories": previous_estimate.calories,
                "protein_g": previous_estimate.protein_g,
                "fat_g": previous_estimate.fat_g,
                "carbs_g": previous_estimate.carbs_g,
            },
            ensure_ascii=False,
        )
        prompt_text = f"Existing estimate: {previous_json}\n\n{FOOD_EDIT_AUDIO_FALLBACK}"
        raw_text = await self._generate_with_key_rotation(
            user_id=user_id,
            media_bytes=audio_bytes,
            mime_type=audio_mime_type,
            prompt_text=prompt_text,
            system_instruction=FOOD_EDIT_PROMPT,
        )
        estimate = parse_food_estimate(raw_text)
        logger.info(
            f"Gemini food edit (audio) completed telegram_user_id={user_id} "
            f"calories={estimate.calories}"
        )
        return estimate

    async def suggest_recipe(self, *, user_id: int, question: str) -> str:
        answer = await self._generate_text_with_key_rotation(
            user_id=user_id,
            tag="coach",
            system_instruction=COACH_PROMPT,
            prompt_text=question,
        )
        logger.info(f"Gemini coach answer completed telegram_user_id={user_id} length={len(answer)}")
        return answer

    async def suggest_deficit_comments(
        self, *, user_id: int, options: list[dict]
    ) -> list[PlanOption]:
        raw_text = await self._generate_text_with_key_rotation(
            user_id=user_id,
            tag="deficit_advisor",
            system_instruction=DEFICIT_ADVISOR_PROMPT,
            prompt_text=json.dumps(options, ensure_ascii=False),
        )
        calories_values = [opt["daily_calories"] for opt in options]
        parsed = parse_plan_options(
            raw_text,
            min_calories=min(calories_values),
            max_calories=max(calories_values),
        )
        logger.info(
            f"Gemini deficit comments completed telegram_user_id={user_id} options={len(parsed)}"
        )
        return parsed

    async def suggest_activity_tasks(
        self, *, user_id: int, target_burn_kcal: float
    ) -> list[ActivityTask]:
        candidates = random.sample(ACTIVITY_CANDIDATES, k=min(8, len(ACTIVITY_CANDIDATES)))
        payload = {
            "target_burn_kcal": round(target_burn_kcal),
            "candidates": [
                {"title": c.title, "hint": c.hint, "category": c.category} for c in candidates
            ],
        }
        raw_text = await self._generate_text_with_key_rotation(
            user_id=user_id,
            tag="activity_tasks",
            system_instruction=ACTIVITY_TASKS_PROMPT,
            prompt_text=json.dumps(payload, ensure_ascii=False),
        )
        tasks = parse_activity_tasks(raw_text)
        logger.info(
            f"Gemini activity tasks completed telegram_user_id={user_id} tasks={len(tasks)}"
        )
        return tasks

    async def analyze_week(self, *, user_id: int, entries: list[dict], target_macros: dict) -> str:
        payload = {"entries": entries, "target_macros": target_macros}
        answer = await self._generate_text_with_key_rotation(
            user_id=user_id,
            tag="weekly_analysis",
            system_instruction=WEEKLY_ANALYSIS_PROMPT,
            prompt_text=json.dumps(payload, ensure_ascii=False),
        )
        logger.info(f"Gemini weekly analysis completed telegram_user_id={user_id}")
        return answer

    async def suggest_recipes(
        self,
        *,
        user_id: int,
        ingredients_text: str,
        week_summary: dict,
        remaining: dict,
        meals_logged_today: int = 0,
    ) -> str:
        payload = {
            "available_ingredients": ingredients_text,
            "week_summary": week_summary,
            "remaining_today": remaining,
            "meals_logged_today": meals_logged_today,
        }
        answer = await self._generate_text_with_key_rotation(
            user_id=user_id,
            tag="recipe_suggestions",
            system_instruction=RECIPE_SUGGESTIONS_PROMPT,
            prompt_text=json.dumps(payload, ensure_ascii=False),
        )
        logger.info(f"Gemini recipe suggestions completed telegram_user_id={user_id}")
        return answer

    async def recognize_food_from_image(
        self,
        *,
        user_id: int,
        image_bytes: bytes,
        image_mime_type: str = "image/jpeg",
        caption: str | None = None,
    ) -> FoodEstimate:
        prompt_text = (caption or "").strip() or FOOD_RECOGNITION_IMAGE_FALLBACK
        logger.info(
            f"Requesting Gemini food recognition from image telegram_user_id={user_id} "
            f"image_bytes={len(image_bytes)} keys_available={len(self._api_keys)}"
        )

        raw_text = await self._generate_with_key_rotation(
            user_id=user_id,
            media_bytes=image_bytes,
            mime_type=image_mime_type,
            prompt_text=prompt_text,
        )
        estimate = parse_food_estimate(raw_text)
        logger.info(
            f"Gemini image food recognition completed telegram_user_id={user_id} "
            f"calories={estimate.calories}"
        )
        return estimate

    async def recognize_food_from_audio(
        self,
        *,
        user_id: int,
        audio_bytes: bytes,
        audio_mime_type: str = "audio/ogg",
    ) -> FoodEstimate:
        logger.info(
            f"Requesting Gemini food recognition from audio telegram_user_id={user_id} "
            f"audio_bytes={len(audio_bytes)} keys_available={len(self._api_keys)}"
        )

        raw_text = await self._generate_with_key_rotation(
            user_id=user_id,
            media_bytes=audio_bytes,
            mime_type=audio_mime_type,
            prompt_text=FOOD_RECOGNITION_AUDIO_FALLBACK,
        )
        estimate = parse_food_estimate(raw_text)
        logger.info(
            f"Gemini audio food recognition completed telegram_user_id={user_id} "
            f"calories={estimate.calories}"
        )
        return estimate

    async def list_ingredients_from_image(
        self,
        *,
        user_id: int,
        image_bytes: bytes,
        image_mime_type: str = "image/jpeg",
    ) -> str:
        logger.info(
            f"Requesting Gemini ingredient recognition from image telegram_user_id={user_id} "
            f"image_bytes={len(image_bytes)}"
        )
        raw_text = await self._generate_with_key_rotation(
            user_id=user_id,
            media_bytes=image_bytes,
            mime_type=image_mime_type,
            prompt_text=INGREDIENT_RECOGNITION_IMAGE_FALLBACK,
            system_instruction=INGREDIENT_RECOGNITION_PROMPT,
        )
        logger.info(f"Gemini ingredient recognition (image) completed telegram_user_id={user_id}")
        return raw_text

    async def list_ingredients_from_audio(
        self,
        *,
        user_id: int,
        audio_bytes: bytes,
        audio_mime_type: str = "audio/ogg",
    ) -> str:
        logger.info(
            f"Requesting Gemini ingredient recognition from audio telegram_user_id={user_id} "
            f"audio_bytes={len(audio_bytes)}"
        )
        raw_text = await self._generate_with_key_rotation(
            user_id=user_id,
            media_bytes=audio_bytes,
            mime_type=audio_mime_type,
            prompt_text=INGREDIENT_RECOGNITION_AUDIO_FALLBACK,
            system_instruction=INGREDIENT_RECOGNITION_PROMPT,
        )
        logger.info(f"Gemini ingredient recognition (audio) completed telegram_user_id={user_id}")
        return raw_text

    async def list_ingredients_from_video(
        self,
        *,
        user_id: int,
        video_bytes: bytes,
        video_mime_type: str = "video/mp4",
    ) -> str:
        logger.info(
            f"Requesting Gemini ingredient recognition from video telegram_user_id={user_id} "
            f"video_bytes={len(video_bytes)}"
        )
        raw_text = await self._generate_with_key_rotation(
            user_id=user_id,
            media_bytes=video_bytes,
            mime_type=video_mime_type,
            prompt_text=INGREDIENT_RECOGNITION_VIDEO_FALLBACK,
            system_instruction=INGREDIENT_RECOGNITION_PROMPT,
        )
        logger.info(f"Gemini ingredient recognition (video) completed telegram_user_id={user_id}")
        return raw_text
