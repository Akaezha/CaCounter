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

SEX_LABELS = {"male": "Мужской", "female": "Женский"}
ACTIVITY_LABELS = {"low": "Низкая", "medium": "Средняя", "high": "Высокая"}
ALCOHOL_LABELS = {"beer": "Пиво", "wine": "Вино", "spirits": "Крепкое"}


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
    await callback.message.edit_text("Укажите ваш пол:", reply_markup=get_sex_keyboard())


def render_profile_text(profile: dict) -> str:
    overdue = is_weight_overdue(profile)
    banner = ""
    if overdue:
        days = (datetime.now(UTC) - profile["expires_on"]).days
        banner = f"⚠️ Обновите вес — прошло {days} дн. с последнего обновления\n\n"

    alcohol_types = profile.get("alcohol_types") or []
    alcohol_kcal = profile.get("alcohol_kcal_per_day", 0.0)
    alcohol_line = "не пью"
    if alcohol_types:
        labels = ", ".join(ALCOHOL_LABELS.get(t, t) for t in alcohol_types)
        alcohol_line = (
            f"{labels}, {profile.get('alcohol_volume_ml', 0):.0f} мл "
            f"{profile.get('alcohol_frequency_per_week', 0):.0f} раз/нед "
            f"(в среднем {alcohol_kcal:.0f} ккал/сутки)"
        )

    food_calories = profile["target_calories"]
    budget_calories = food_calories + alcohol_kcal
    breakdown_line = f"<b>Бюджет на день: {budget_calories:.0f} ккал/сутки</b>\n"
    if alcohol_kcal > 0:
        breakdown_line += f"На еду: {food_calories:.0f} ккал + на алкоголь: {alcohol_kcal:.0f} ккал\n"
    else:
        breakdown_line = f"<b>Целевая калорийность: {food_calories:.0f} ккал/сутки</b>\n"

    clamp_warning = ""
    if profile.get("deficit_was_clamped"):
        clamp_warning = (
            f"⚠️ Запрошенный дефицит был слишком большим — ограничили бюджет, "
            f"чтобы не уйти ниже безопасного минимума {profile.get('safe_floor_calories', 0):.0f} ккал.\n\n"
        )
    elif alcohol_kcal > 0 and food_calories < profile.get("bmr", 0):
        lighter_alcohol = alcohol_kcal / 2
        breakdown_line += (
            f"⚠️ Алкоголь съедает большую часть бюджета — на еду остаётся мало. "
            f"Это ваш выбор, дефицит тут ни при чём: сократите порцию вдвое — "
            f"и на еду освободится ещё ~{lighter_alcohol:.0f} ккал.\n"
        )

    return (
        f"{banner}<b>Мои данные</b>\n\n"
        f"Пол: {SEX_LABELS.get(profile['sex'], profile['sex'])}\n"
        f"Рост: {profile['height_cm']:.0f} см\n"
        f"Вес: {profile['weight_kg']:.1f} кг\n"
        f"Возраст: {profile['age']}\n"
        f"Активность: {ACTIVITY_LABELS.get(profile['activity_level'], profile['activity_level'])}\n"
        f"Желаемый вес: {profile['target_weight_kg']:.1f} кг\n"
        f"Алкоголь: {alcohol_line}\n\n"
        f"BMR: {profile['bmr']:.0f} ккал, поддержание (TDEE): {profile['tdee']:.0f} ккал\n"
        f"Выбранный дефицит: {profile['deficit_kcal_per_day']:.0f} ккал/сутки\n\n"
        f"{clamp_warning}"
        f"{breakdown_line}"
        f"Белки: {profile['target_protein_g']:.0f} г, "
        f"Жиры: {profile['target_fat_g']:.0f} г, "
        f"Углеводы: {profile['target_carbs_g']:.0f} г"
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
    await callback.message.edit_text("Введите ваш рост в см (например: 175):")


@router.message(ProfileSurvey.waiting_for_height, F.text)
async def handle_height(message: Message, state: FSMContext) -> None:
    value = _parse_positive_float(message.text, min_value=100, max_value=250)
    if value is None:
        await message.answer("Введите рост числом от 100 до 250 см.")
        return
    await state.update_data(height_cm=value)
    await state.set_state(ProfileSurvey.waiting_for_weight)
    await message.answer("Введите ваш текущий вес в кг (например: 70.5):")


@router.message(ProfileSurvey.waiting_for_weight, F.text)
async def handle_weight(message: Message, state: FSMContext) -> None:
    value = _parse_positive_float(message.text, min_value=30, max_value=300)
    if value is None:
        await message.answer("Введите вес числом от 30 до 300 кг.")
        return
    await state.update_data(weight_kg=value)
    await state.set_state(ProfileSurvey.waiting_for_age)
    await message.answer("Введите ваш возраст (полных лет):")


@router.message(ProfileSurvey.waiting_for_age, F.text)
async def handle_age(message: Message, state: FSMContext) -> None:
    value = _parse_age(message.text)
    if value is None:
        await message.answer("Введите возраст числом от 10 до 120 лет.")
        return
    await state.update_data(age=value)
    await state.set_state(ProfileSurvey.waiting_for_activity)
    await message.answer("Выберите уровень активности:", reply_markup=get_activity_keyboard())


@router.callback_query(ProfileSurvey.waiting_for_activity, F.data.startswith("profile_activity:"))
async def handle_activity(callback: CallbackQuery, state: FSMContext) -> None:
    activity_level = callback.data.split(":", 1)[1]
    await state.update_data(activity_level=activity_level)
    await state.set_state(ProfileSurvey.waiting_for_target_weight)
    await callback.answer()
    await callback.message.edit_text("Введите желаемый вес в кг:")


@router.message(ProfileSurvey.waiting_for_target_weight, F.text)
async def handle_target_weight(message: Message, state: FSMContext) -> None:
    value = _parse_positive_float(message.text, min_value=30, max_value=300)
    if value is None:
        await message.answer("Введите желаемый вес числом от 30 до 300 кг.")
        return
    await state.update_data(target_weight_kg=value, alcohol_types=[])
    await state.set_state(ProfileSurvey.waiting_for_alcohol_type)
    await message.answer(
        "Какой алкоголь пьёте? Можно выбрать несколько, потом нажмите «Готово».",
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
            await callback.answer("Выберите хотя бы один тип или «Не пью».", show_alert=True)
            return
        await state.set_state(ProfileSurvey.waiting_for_alcohol_frequency)
        await callback.message.edit_text("Сколько раз в неделю в среднем выпиваете?")
        return

    if choice in selected:
        selected.remove(choice)
    else:
        selected.append(choice)
    await state.update_data(alcohol_types=selected)
    await callback.message.edit_text(
        "Какой алкоголь пьёте? Можно выбрать несколько, потом нажмите «Готово».",
        reply_markup=get_alcohol_type_keyboard(selected),
    )


@router.message(ProfileSurvey.waiting_for_alcohol_frequency, F.text)
async def handle_alcohol_frequency(message: Message, state: FSMContext) -> None:
    value = _parse_positive_float(message.text, min_value=0, max_value=21)
    if value is None:
        await message.answer("Введите число раз в неделю от 0 до 21.")
        return
    await state.update_data(alcohol_frequency_per_week=value)
    await state.set_state(ProfileSurvey.waiting_for_alcohol_volume)
    await message.answer("Сколько мл за раз (например: 500 для пива, 150 для вина)?")


@router.message(ProfileSurvey.waiting_for_alcohol_volume, F.text)
async def handle_alcohol_volume(
    message: Message, state: FSMContext, gemini_client: GeminiClient
) -> None:
    value = _parse_positive_float(message.text, min_value=0, max_value=5000)
    if value is None:
        await message.answer("Введите объём в мл числом от 0 до 5000.")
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

    # Дефицит считаем от полного TDEE (без вычета алкоголя) — safe floor защищает
    # общий бюджет калорий, а не то, сколько из него уходит на еду. Алкоголь вычитаем
    # из уже посчитанного бюджета отдельно, ниже, без повторного клэмпа: если человек
    # пьёт много, на еду остаётся мало — это его выбор, а не баг расчёта.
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
            "🍻 Это многовато алкоголя — заложили максимум ~30% от нормы, иначе будет тяжело.\n"
        )
    elif alcohol_kcal > 0:
        lines.append(f"🍻 Учли ваш алкоголь: −{alcohol_kcal:.0f} ккал/сутки, пейте свою норму спокойно.\n")

    lines.append("<b>Выберите вариант дефицита:</b>\n")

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
            f"⚠️ Ограничено безопасным минимумом {option.calories.safe_floor:.0f} ккал\n"
            if option.calories.was_clamped
            else ""
        )
        lines.append(
            f"<b>Вариант {index}: {option.label}</b>\n"
            f"{option.calories.calories:.0f} ккал/сутки, "
            f"темп ~{option.rate_kg_per_month:.1f} кг/мес\n"
            f"{clamp_note}"
            f"{note}\n"
        )

    text = "\n".join(lines)
    button_labels = [
        f"{option.label} ({option.calories.calories:.0f} ккал)" for option in options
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
    # budget_calories = TDEE минус дефицит, зажатый безопасным минимумом — это то, что
    # человек может съесть+выпить за день. Алкоголь вычитаем уже отсюда, без повторного
    # клэмпа: если алкоголя много, на еду останется мало — это выбор пользователя.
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
            "Введите желаемый дефицит в ккал/сутки (0 — поддержание, положительное число — дефицит):"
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
        await message.answer("Введите дефицит числом от -1000 (профицит) до 1500 ккал.")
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
    await callback.message.edit_text("Введите ваш текущий вес в кг:")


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
        await message.answer("Введите вес числом от 30 до 300 кг.")
        return

    profile = await user_profile_repo.get_by_telegram_id(user_id)
    if profile is None:
        await message.answer("Сначала заполните «Мои данные».", reply_markup=get_main_menu())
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
