import json
import secrets
from dataclasses import dataclass

from app.logger import get_logger

logger = get_logger(__name__)


def _strip_json_fence(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        cleaned = cleaned.removeprefix("json").strip()
    return cleaned


@dataclass(slots=True)
class FoodEstimate:
    description: str
    calories: float
    protein_g: float
    fat_g: float
    carbs_g: float


def parse_food_estimate(raw_text: str) -> FoodEstimate:
    try:
        data = json.loads(_strip_json_fence(raw_text))
    except json.JSONDecodeError:
        logger.warning(f"Failed to parse food estimate JSON: {raw_text!r}")
        raise RuntimeError("Model returned a non-JSON food estimate")

    return FoodEstimate(
        description=str(data.get("description", "")).strip() or "Приём пищи",
        calories=float(data.get("calories", 0)),
        protein_g=float(data.get("protein_g", 0)),
        fat_g=float(data.get("fat_g", 0)),
        carbs_g=float(data.get("carbs_g", 0)),
    )


@dataclass(slots=True)
class PlanOption:
    label: str
    calories: float
    rate_kg_per_month: float
    note: str


def parse_plan_options(
    raw_text: str,
    *,
    min_calories: float,
    max_calories: float,
) -> list[PlanOption]:
    try:
        data = json.loads(_strip_json_fence(raw_text))
    except json.JSONDecodeError:
        logger.warning(f"Failed to parse plan options JSON: {raw_text!r}")
        raise RuntimeError("Model returned non-JSON plan options")

    if not isinstance(data, list) or not data:
        raise RuntimeError("Model returned no plan options")

    options: list[PlanOption] = []
    for item in data:
        calories = float(item.get("daily_calories", 0))
        clamped_calories = min(max(calories, min_calories), max_calories)
        options.append(
            PlanOption(
                label=str(item.get("label", "")).strip() or "Вариант",
                calories=clamped_calories,
                rate_kg_per_month=float(item.get("rate_kg_per_month", 0)),
                note=str(item.get("note", "")).strip(),
            )
        )
    return options


@dataclass(slots=True)
class ActivityTask:
    code: str
    title: str
    description: str
    burn_kcal: float


def parse_activity_tasks(raw_text: str) -> list[ActivityTask]:
    try:
        data = json.loads(_strip_json_fence(raw_text))
    except json.JSONDecodeError:
        logger.warning(f"Failed to parse activity tasks JSON: {raw_text!r}")
        raise RuntimeError("Model returned non-JSON activity tasks")

    if not isinstance(data, list) or not data:
        raise RuntimeError("Model returned no activity tasks")

    tasks: list[ActivityTask] = []
    for item in data:
        tasks.append(
            ActivityTask(
                code=secrets.token_hex(4),
                title=str(item.get("title", "")).strip() or "Задание",
                description=str(item.get("description", "")).strip(),
                burn_kcal=float(item.get("burn_kcal", 0)),
            )
        )
    return tasks
