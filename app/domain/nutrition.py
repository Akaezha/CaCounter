import math
from dataclasses import dataclass
from typing import Literal

Sex = Literal["male", "female"]
ActivityLevel = Literal["low", "medium", "high"]
BodyFrame = Literal["astenik", "normostenik", "hyperstenik"]

KCAL_PER_KG_FAT = 7700
PROTEIN_KCAL_PER_G = 4
FAT_KCAL_PER_G = 9
CARBS_KCAL_PER_G = 4

ACTIVITY_MULTIPLIERS: dict[ActivityLevel, float] = {
    "low": 1.2,
    "medium": 1.55,
    "high": 1.725,
}

MACRO_SPLIT = {"protein": 0.30, "fat": 0.30, "carbs": 0.40}

MIN_SAFE_CALORIES: dict[Sex, float] = {"male": 1500, "female": 1200}


@dataclass(slots=True)
class CalorieTarget:
    calories: float
    was_clamped: bool
    safe_floor: float


def bmi(weight_kg: float, height_cm: float) -> float:
    height_m = height_cm / 100
    return weight_kg / (height_m**2)


def body_frame(sex: Sex, wrist_cm: float, height_cm: float) -> BodyFrame:
    """Solovyov index: height / wrist circumference."""
    index = height_cm / wrist_cm
    if sex == "male":
        if index > 10.4:
            return "astenik"
        if index >= 9.6:
            return "normostenik"
        return "hyperstenik"

    if index > 11.0:
        return "astenik"
    if index >= 10.2:
        return "normostenik"
    return "hyperstenik"


def body_fat_percent(
    sex: Sex,
    *,
    waist_cm: float,
    neck_cm: float,
    height_cm: float,
    hip_cm: float | None = None,
) -> float:
    """US Navy formula (the accurate one, using neck circumference).

    Men: 495 / (1.0324 - 0.19077*log10(waist-neck) + 0.15456*log10(height)) - 450
    Women: 495 / (1.29579 - 0.35004*log10(waist+hip-neck) + 0.22100*log10(height)) - 450
    """
    if sex == "male":
        return (
            495
            / (
                1.0324
                - 0.19077 * math.log10(waist_cm - neck_cm)
                + 0.15456 * math.log10(height_cm)
            )
            - 450
        )

    if hip_cm is None:
        raise ValueError("hip_cm is required for female body fat calculation")

    return (
        495
        / (
            1.29579
            - 0.35004 * math.log10(waist_cm + hip_cm - neck_cm)
            + 0.22100 * math.log10(height_cm)
        )
        - 450
    )


def bmr(sex: Sex, weight_kg: float, height_cm: float, age: int) -> float:
    """Mifflin-St Jeor formula."""
    base = 10 * weight_kg + 6.25 * height_cm - 5 * age
    return base + 5 if sex == "male" else base - 161


def activity_multiplier(level: ActivityLevel) -> float:
    return ACTIVITY_MULTIPLIERS[level]


def target_calories(
    *,
    bmr_value: float,
    activity_level: ActivityLevel,
    current_weight_kg: float,
    target_weight_kg: float,
    rate_kg_per_month: float,
    sex: Sex,
) -> CalorieTarget:
    tdee = bmr_value * activity_multiplier(activity_level)
    daily_adjustment = rate_kg_per_month * KCAL_PER_KG_FAT / 30

    if target_weight_kg < current_weight_kg:
        raw = tdee - daily_adjustment
    elif target_weight_kg > current_weight_kg:
        raw = tdee + daily_adjustment
    else:
        raw = tdee

    safe_floor = max(MIN_SAFE_CALORIES[sex], bmr_value)
    clamped = max(raw, safe_floor)
    return CalorieTarget(calories=clamped, was_clamped=clamped != raw, safe_floor=safe_floor)


def clamp_calories(calories: float, *, sex: Sex, bmr_value: float) -> CalorieTarget:
    safe_floor = max(MIN_SAFE_CALORIES[sex], bmr_value)
    clamped = max(calories, safe_floor)
    return CalorieTarget(calories=clamped, was_clamped=clamped != calories, safe_floor=safe_floor)


@dataclass(slots=True)
class DeficitOption:
    label: str
    deficit_kcal_per_day: float
    calories: CalorieTarget
    rate_kg_per_month: float


def deficit_options(
    *, maintenance_calories: float, sex: Sex, bmr_value: float, wants_to_gain: bool
) -> list[DeficitOption]:
    """Three standard deficit/surplus points, calculated by code (not the LLM)."""
    if wants_to_gain:
        steps = [
            ("Maintenance", 0),
            ("Gentle bulk", -300),
            ("Proper bulk", -500),
        ]
    else:
        steps = [
            ("Gentle cut", 300),
            ("Solid cut", 500),
            ("Maintenance", 0),
        ]

    options = []
    for label, deficit in steps:
        calories = clamp_calories(maintenance_calories - deficit, sex=sex, bmr_value=bmr_value)
        rate_kg_per_month = -deficit * 30 / KCAL_PER_KG_FAT
        options.append(
            DeficitOption(
                label=label,
                deficit_kcal_per_day=deficit,
                calories=calories,
                rate_kg_per_month=rate_kg_per_month,
            )
        )
    return options


def macros_from_calories(calories: float) -> tuple[float, float, float]:
    protein_g = calories * MACRO_SPLIT["protein"] / PROTEIN_KCAL_PER_G
    fat_g = calories * MACRO_SPLIT["fat"] / FAT_KCAL_PER_G
    carbs_g = calories * MACRO_SPLIT["carbs"] / CARBS_KCAL_PER_G
    return protein_g, fat_g, carbs_g
