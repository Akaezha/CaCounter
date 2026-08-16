from datetime import UTC, datetime

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.db.user_profiles_repo import UserProfileRepository
from app.domain import deficit_ledger, nutrition
from app.llm.gemini_client import GeminiClient
from telegram_bot.access import authorized_user_id
from telegram_bot.config import BotSettings
from telegram_bot.keyboards import (
    get_activity_keyboard,
    get_alcohol_type_keyboard,
    get_deficit_options_keyboard,
    get_main_menu,
    get_profile_menu,
    get_sex_keyboard,
)
from telegram_bot.states import ProfileSurvey, WeightUpdate
from app.logger import get_logger

logger = get_logger(__name__)

router = Router(name=__name__)

SEX_LABELS = {"male": "Male", "female": "Female"}
ACTIVITY_LABELS = {"low": "Low", "medium": "Medium", "high": "High"}
ALCOHOL_LABELS = {"beer": "Beer", "wine": "Wine", "spirits": "Spirits"}


def _parse_positive_float(text: str, *, min_value: float, max_value: float) -> float | None:
    try:
        value = float(text.strip().replace(",", "."))
    except ValueError:
        return None
    if not (min_value <= value <= max_value):
        return None
    return value


def _parse_age(text: str) -> int | None:
    try:
        value = int(text.strip())
    except ValueError:
        return None
    if not (10 <= value <= 120):
        return None
    return value


def is_weight_overdue(profile: dict) -> bool:
    expires_on = profile.get("expires_on")
    return bool(expires_on and expires_on < datetime.now(UTC))


async def _start_survey(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(ProfileSurvey.waiting_for_sex)
    await callback.message.edit_text("What's your sex?", reply_markup=get_sex_keyboard())


def render_profile_text(profile: dict) -> str:
    overdue = is_weight_overdue(profile)
    banner = ""
    if overdue:
        days = (datetime.now(UTC) - profile["expires_on"]).days
        banner = f"⚠️ Time to update your weight — it's been {days} days since last time\n\n"

    alcohol_types = profile.get("alcohol_types") or []
    alcohol_kcal = profile.get("alcohol_kcal_per_day", 0.0)
    alcohol_line = "doesn't drink"
    if alcohol_types:
        labels = ", ".join(ALCOHOL_LABELS.get(t, t) for t in alcohol_types)
        alcohol_line = (
            f"{labels}, {profile.get('alcohol_volume_ml', 0):.0f} ml "
            f"{profile.get('alcohol_frequency_per_week', 0):.0f} times/week "
            f"(averaging {alcohol_kcal:.0f} kcal/day)"
        )

    food_calories = profile["target_calories"]
    budget_calories = food_calories + alcohol_kcal
    breakdown_line = f"<b>Daily budget: {budget_calories:.0f} kcal/day</b>\n"
    if alcohol_kcal > 0:
        breakdown_line += f"For food: {food_calories:.0f} kcal + for drinks: {alcohol_kcal:.0f} kcal\n"
    else:
        breakdown_line = f"<b>Target calories: {food_calories:.0f} kcal/day</b>\n"

    clamp_warning = ""
    if profile.get("deficit_was_clamped"):
        clamp_warning = (
            f"⚠️ The deficit you asked for was a bit much — capped your budget "
            f"so it doesn't drop below the safe minimum of {profile.get('safe_floor_calories', 0):.0f} kcal.\n\n"
        )
    elif alcohol_kcal > 0 and food_calories < profile.get("bmr", 0):
        lighter_alcohol = alcohol_kcal / 2
        breakdown_line += (
            f"⚠️ Drinks are eating up most of the budget, so not much is left for food. "
            f"That's your call, nothing to do with the deficit — halve the portion "
            f"and you'll free up another ~{lighter_alcohol:.0f} kcal for food.\n"
        )

    return (
        f"{banner}<b>My data</b>\n\n"
        f"Sex: {SEX_LABELS.get(profile['sex'], profile['sex'])}\n"
        f"Height: {profile['height_cm']:.0f} cm\n"
        f"Weight: {profile['weight_kg']:.1f} kg\n"
        f"Age: {profile['age']}\n"
        f"Activity: {ACTIVITY_LABELS.get(profile['activity_level'], profile['activity_level'])}\n"
        f"Target weight: {profile['target_weight_kg']:.1f} kg\n"
        f"Alcohol: {alcohol_line}\n\n"
        f"BMR: {profile['bmr']:.0f} kcal, maintenance (TDEE): {profile['tdee']:.0f} kcal\n"
        f"Chosen deficit: {profile['deficit_kcal_per_day']:.0f} kcal/day\n\n"
        f"{clamp_warning}"
        f"{breakdown_line}"
        f"Protein: {profile['target_protein_g']:.0f} g, "
        f"Fat: {profile['target_fat_g']:.0f} g, "
        f"Carbs: {profile['target_carbs_g']:.0f} g"
    )


@router.callback_query(lambda c: c.data == "action:profile")
async def callback_profile(
    callback: CallbackQuery,
    state: FSMContext,
    bot_settings: BotSettings,
    user_profile_repo: UserProfileRepository,
) -> None:
    user_id = authorized_user_id(callback, bot_settings)
    if user_id is None:
        await callback.answer()
        return

    await callback.answer()

    if await user_profile_repo.is_complete(user_id):
        profile = await user_profile_repo.get_by_telegram_id(user_id)
        await callback.message.edit_text(
            render_profile_text(profile), reply_markup=get_profile_menu(is_weight_overdue(profile))
        )
        return

    await _start_survey(callback, state)


@router.callback_query(lambda c: c.data == "action:profile_edit")
async def callback_profile_edit(callback: CallbackQuery, state: FSMContext, bot_settings: BotSettings) -> None:
    if authorized_user_id(callback, bot_settings) is None:
        await callback.answer()
        return
    await callback.answer()
    await _start_survey(callback, state)


@router.callback_query(ProfileSurvey.waiting_for_sex, F.data.startswith("profile_sex:"))
async def handle_sex(callback: CallbackQuery, state: FSMContext) -> None:
    sex = callback.data.split(":", 1)[1]
    await state.update_data(sex=sex)
    await state.set_state(ProfileSurvey.waiting_for_height)
    await callback.answer()
    await callback.message.edit_text("What's your height in cm (e.g. 175)?")


@router.message(ProfileSurvey.waiting_for_height, F.text)
async def handle_height(message: Message, state: FSMContext) -> None:
    value = _parse_positive_float(message.text, min_value=100, max_value=250)
    if value is None:
        await message.answer("Give us your height as a number between 100 and 250 cm.")
        return
    await state.update_data(height_cm=value)
    await state.set_state(ProfileSurvey.waiting_for_weight)
    await message.answer("What's your current weight in kg (e.g. 70.5)?")


@router.message(ProfileSurvey.waiting_for_weight, F.text)
async def handle_weight(message: Message, state: FSMContext) -> None:
    value = _parse_positive_float(message.text, min_value=30, max_value=300)
    if value is None:
        await message.answer("Give us your weight as a number between 30 and 300 kg.")
        return
    await state.update_data(weight_kg=value)
    await state.set_state(ProfileSurvey.waiting_for_age)
    await message.answer("How old are you?")


@router.message(ProfileSurvey.waiting_for_age, F.text)
async def handle_age(message: Message, state: FSMContext) -> None:
    value = _parse_age(message.text)
    if value is None:
        await message.answer("Give us your age as a number between 10 and 120.")
        return
    await state.update_data(age=value)
    await state.set_state(ProfileSurvey.waiting_for_activity)
    await message.answer("Pick your activity level:", reply_markup=get_activity_keyboard())


@router.callback_query(ProfileSurvey.waiting_for_activity, F.data.startswith("profile_activity:"))
async def handle_activity(callback: CallbackQuery, state: FSMContext) -> None:
    activity_level = callback.data.split(":", 1)[1]
    await state.update_data(activity_level=activity_level)
    await state.set_state(ProfileSurvey.waiting_for_target_weight)
    await callback.answer()
    await callback.message.edit_text("What's your target weight in kg?")


@router.message(ProfileSurvey.waiting_for_target_weight, F.text)
async def handle_target_weight(message: Message, state: FSMContext) -> None:
    value = _parse_positive_float(message.text, min_value=30, max_value=300)
    if value is None:
        await message.answer("Give us your target weight as a number between 30 and 300 kg.")
        return
    await state.update_data(target_weight_kg=value, alcohol_types=[])
    await state.set_state(ProfileSurvey.waiting_for_alcohol_type)
    await message.answer(
        "What do you drink? Pick as many as you like, then hit “Done”.",
        reply_markup=get_alcohol_type_keyboard([]),
    )


@router.callback_query(ProfileSurvey.waiting_for_alcohol_type, F.data.startswith("alcohol_type:"))
async def handle_alcohol_type(
    callback: CallbackQuery, state: FSMContext, gemini_client: GeminiClient
) -> None:
    choice = callback.data.split(":", 1)[1]
    await callback.answer()

    if choice == "none":
        await state.update_data(
            alcohol_types=[], alcohol_frequency_per_week=0.0, alcohol_volume_ml=0.0
        )
        await _finish_alcohol_step(callback, state, gemini_client)
        return

    data = await state.get_data()
    selected: list[str] = data.get("alcohol_types", [])

    if choice == "done":
        if not selected:
            await callback.answer("Pick at least one type, or “I don't drink”.", show_alert=True)
            return
        await state.set_state(ProfileSurvey.waiting_for_alcohol_frequency)
        await callback.message.edit_text("How many times a week do you drink, on average?")
        return

    if choice in selected:
        selected.remove(choice)
    else:
        selected.append(choice)
    await state.update_data(alcohol_types=selected)
    await callback.message.edit_text(
        "What do you drink? Pick as many as you like, then hit “Done”.",
        reply_markup=get_alcohol_type_keyboard(selected),
    )


@router.message(ProfileSurvey.waiting_for_alcohol_frequency, F.text)
async def handle_alcohol_frequency(message: Message, state: FSMContext) -> None:
    value = _parse_positive_float(message.text, min_value=0, max_value=21)
    if value is None:
        await message.answer("Give us a number of times per week between 0 and 21.")
        return
    await state.update_data(alcohol_frequency_per_week=value)
    await state.set_state(ProfileSurvey.waiting_for_alcohol_volume)
    await message.answer("How many ml per drink (e.g. 500 for a beer, 150 for wine)?")


@router.message(ProfileSurvey.waiting_for_alcohol_volume, F.text)
async def handle_alcohol_volume(
    message: Message, state: FSMContext, gemini_client: GeminiClient
) -> None:
    value = _parse_positive_float(message.text, min_value=0, max_value=5000)
    if value is None:
        await message.answer("Give us a volume in ml between 0 and 5000.")
        return
    await state.update_data(alcohol_volume_ml=value)
    await _finish_alcohol_step(message, state, gemini_client)


async def _finish_alcohol_step(
    event: Message | CallbackQuery, state: FSMContext, gemini_client: GeminiClient
) -> None:
    data = await state.get_data()

    bmr_value = nutrition.bmr(data["sex"], data["weight_kg"], data["height_cm"], data["age"])
    tdee = bmr_value * nutrition.activity_multiplier(data["activity_level"])

    alcohol_types = data.get("alcohol_types", [])
    alcohol_was_clamped = False
    if alcohol_types:
        avg_kcal_per_100ml = sum(
            deficit_ledger.ALCOHOL_KCAL_PER_100ML[t] for t in alcohol_types
        ) / len(alcohol_types)
        raw_alcohol_kcal = deficit_ledger.alcohol_kcal_per_day(
            kcal_per_100ml=avg_kcal_per_100ml,
            volume_ml=data.get("alcohol_volume_ml", 0.0),
            frequency_per_week=data.get("alcohol_frequency_per_week", 0.0),
        )
        alcohol_kcal, alcohol_was_clamped = deficit_ledger.clamp_alcohol_kcal(
            raw_alcohol_kcal, tdee
        )
    else:
        alcohol_kcal = 0.0

    # We calculate the deficit from the full TDEE (before subtracting alcohol) — the safe
    # floor protects the overall calorie budget, not how much of it goes on food. Alcohol
    # gets subtracted from the already-calculated budget separately, below, without a second
    # clamp: if someone drinks a lot, less is left for food — that's their choice, not a bug.
    await state.update_data(
        bmr=bmr_value,
        tdee=tdee,
        alcohol_kcal_per_day=alcohol_kcal,
        alcohol_was_clamped=alcohol_was_clamped,
        maintenance_after_alcohol=tdee,
    )

    options = nutrition.deficit_options(
        maintenance_calories=tdee,
        sex=data["sex"],
        bmr_value=bmr_value,
        wants_to_gain=data["target_weight_kg"] > data["weight_kg"],
    )
    await state.update_data(
        deficit_options=[
            {
                "label": o.label,
                "deficit_kcal_per_day": o.deficit_kcal_per_day,
                "daily_calories": o.calories.calories,
                "rate_kg_per_month": o.rate_kg_per_month,
                "was_clamped": o.calories.was_clamped,
                "safe_floor": o.calories.safe_floor,
            }
            for o in options
        ]
    )
    await state.set_state(ProfileSurvey.waiting_for_deficit_choice)

    lines = []
    if alcohol_was_clamped:
        lines.append(
            "🍻 That's quite a lot of drinking — capped it at roughly ~30% of your budget, otherwise it'd be rough.\n"
        )
    elif alcohol_kcal > 0:
        lines.append(f"🍻 Factored in your drinking: −{alcohol_kcal:.0f} kcal/day, enjoy it as normal.\n")

    lines.append("<b>Pick your deficit plan:</b>\n")

    comments_by_label: dict[str, str] = {}
    try:
        commented = await gemini_client.suggest_deficit_comments(
            user_id=event.from_user.id,
            options=[
                {
                    "label": o.label,
                    "daily_calories": round(o.calories.calories),
                    "rate_kg_per_month": round(o.rate_kg_per_month, 1),
                }
                for o in options
            ],
        )
        comments_by_label = {c.label: c.note for c in commented}
    except Exception:
        logger.exception("Deficit comments request failed, showing options without notes")

    for index, option in enumerate(options, start=1):
        note = comments_by_label.get(option.label, "")
        clamp_note = (
            f"⚠️ Capped at the safe minimum of {option.calories.safe_floor:.0f} kcal\n"
            if option.calories.was_clamped
            else ""
        )
        lines.append(
            f"<b>Option {index}: {option.label}</b>\n"
            f"{option.calories.calories:.0f} kcal/day, "
            f"pace ~{option.rate_kg_per_month:.1f} kg/month\n"
            f"{clamp_note}"
            f"{note}\n"
        )

    text = "\n".join(lines)
    button_labels = [
        f"{option.label} ({option.calories.calories:.0f} kcal)" for option in options
    ]
    keyboard = get_deficit_options_keyboard(button_labels)
    if isinstance(event, CallbackQuery):
        await event.message.edit_text(text, reply_markup=keyboard)
    else:
        await event.answer(text, reply_markup=keyboard)


async def _save_profile(
    event: Message | CallbackQuery,
    state: FSMContext,
    user_profile_repo: UserProfileRepository,
    *,
    user_id: int,
    data: dict,
    deficit_kcal_per_day: float,
    budget_calories: float,
    deficit_was_clamped: bool = False,
    safe_floor_calories: float = 0.0,
) -> None:
    alcohol_kcal = data.get("alcohol_kcal_per_day", 0.0)
    # budget_calories = TDEE minus the deficit, clamped to the safe minimum — this is what
    # someone can eat+drink in a day. Alcohol is subtracted from that already, without a
    # second clamp: if they drink a lot, less is left for food — that's their choice.
    food_calories = max(budget_calories - alcohol_kcal, 0.0)
    protein_g, fat_g, carbs_g = nutrition.macros_from_calories(food_calories)

    await user_profile_repo.save_onboarding_result(
        telegram_user_id=user_id,
        sex=data["sex"],
        height_cm=data["height_cm"],
        weight_kg=data["weight_kg"],
        age=data["age"],
        activity_level=data["activity_level"],
        target_weight_kg=data["target_weight_kg"],
        alcohol_types=data.get("alcohol_types", []),
        alcohol_frequency_per_week=data.get("alcohol_frequency_per_week", 0.0),
        alcohol_volume_ml=data.get("alcohol_volume_ml", 0.0),
        alcohol_kcal_per_day=alcohol_kcal,
        alcohol_was_clamped=data.get("alcohol_was_clamped", False),
        bmr=data["bmr"],
        tdee=data["tdee"],
        maintenance_calories=data["tdee"],
        deficit_kcal_per_day=deficit_kcal_per_day,
        target_calories=food_calories,
        target_protein_g=protein_g,
        target_fat_g=fat_g,
        target_carbs_g=carbs_g,
        deficit_was_clamped=deficit_was_clamped,
        safe_floor_calories=safe_floor_calories,
    )
    await state.clear()

    profile = await user_profile_repo.get_by_telegram_id(user_id)
    text = render_profile_text(profile)
    keyboard = get_profile_menu(is_weight_overdue(profile))
    if isinstance(event, CallbackQuery):
        await event.message.edit_text(text, reply_markup=keyboard)
    else:
        await event.answer(text, reply_markup=keyboard)


@router.callback_query(ProfileSurvey.waiting_for_deficit_choice, F.data.startswith("deficit_plan:"))
async def handle_deficit_choice(
    callback: CallbackQuery,
    state: FSMContext,
    user_profile_repo: UserProfileRepository,
) -> None:
    user_id = callback.from_user.id
    choice = callback.data.split(":", 1)[1]
    await callback.answer()

    if choice == "custom":
        await state.set_state(ProfileSurvey.waiting_for_custom_deficit)
        await callback.message.edit_text(
            "What deficit do you want in kcal/day (0 = maintenance, a positive number = deficit)?"
        )
        return

    data = await state.get_data()
    options = data.get("deficit_options", [])
    index = int(choice)
    if index >= len(options):
        return

    chosen = options[index]
    await _save_profile(
        callback,
        state,
        user_profile_repo,
        user_id=user_id,
        data=data,
        deficit_kcal_per_day=chosen["deficit_kcal_per_day"],
        budget_calories=chosen["daily_calories"],
        deficit_was_clamped=chosen.get("was_clamped", False),
        safe_floor_calories=chosen.get("safe_floor", 0.0),
    )


@router.message(ProfileSurvey.waiting_for_custom_deficit, F.text)
async def handle_custom_deficit(
    message: Message,
    state: FSMContext,
    user_profile_repo: UserProfileRepository,
) -> None:
    user_id = message.from_user.id if message.from_user else None
    if user_id is None:
        return

    value = _parse_positive_float(message.text, min_value=-1000, max_value=1500)
    if value is None:
        await message.answer("Give us a deficit between -1000 (surplus) and 1500 kcal.")
        return

    data = await state.get_data()
    calorie_target = nutrition.clamp_calories(
        data["maintenance_after_alcohol"] - value, sex=data["sex"], bmr_value=data["bmr"]
    )
    await _save_profile(
        message,
        state,
        user_profile_repo,
        user_id=user_id,
        data=data,
        deficit_kcal_per_day=value,
        budget_calories=calorie_target.calories,
        deficit_was_clamped=calorie_target.was_clamped,
        safe_floor_calories=calorie_target.safe_floor,
    )


@router.callback_query(lambda c: c.data == "action:update_weight")
async def callback_update_weight(callback: CallbackQuery, state: FSMContext, bot_settings: BotSettings) -> None:
    if authorized_user_id(callback, bot_settings) is None:
        await callback.answer()
        return
    await callback.answer()
    await state.set_state(WeightUpdate.waiting_for_weight)
    await callback.message.edit_text("What's your current weight in kg?")


@router.message(WeightUpdate.waiting_for_weight, F.text)
async def handle_weight_update(
    message: Message,
    state: FSMContext,
    user_profile_repo: UserProfileRepository,
) -> None:
    user_id = message.from_user.id if message.from_user else None
    if user_id is None:
        return

    value = _parse_positive_float(message.text, min_value=30, max_value=300)
    if value is None:
        await message.answer("Give us your weight as a number between 30 and 300 kg.")
        return

    profile = await user_profile_repo.get_by_telegram_id(user_id)
    if profile is None:
        await message.answer("Fill in “My data” first.", reply_markup=get_main_menu())
        await state.clear()
        return

    bmr_value = nutrition.bmr(profile["sex"], value, profile["height_cm"], profile["age"])
    tdee = bmr_value * nutrition.activity_multiplier(profile["activity_level"])
    alcohol_kcal = profile.get("alcohol_kcal_per_day", 0.0)
    calorie_target = nutrition.clamp_calories(
        tdee - profile["deficit_kcal_per_day"], sex=profile["sex"], bmr_value=bmr_value
    )
    food_calories = max(calorie_target.calories - alcohol_kcal, 0.0)
    protein_g, fat_g, carbs_g = nutrition.macros_from_calories(food_calories)

    await user_profile_repo.update_weight(
        telegram_user_id=user_id,
        weight_kg=value,
        bmr=bmr_value,
        tdee=tdee,
        maintenance_calories=tdee,
        target_calories=food_calories,
        target_protein_g=protein_g,
        target_fat_g=fat_g,
        target_carbs_g=carbs_g,
        deficit_was_clamped=calorie_target.was_clamped,
        safe_floor_calories=calorie_target.safe_floor,
    )
    await state.clear()

    profile = await user_profile_repo.get_by_telegram_id(user_id)
    await message.answer(render_profile_text(profile), reply_markup=get_profile_menu(False))
