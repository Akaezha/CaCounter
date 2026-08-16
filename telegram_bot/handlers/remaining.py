from datetime import UTC, datetime, timedelta

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from app.db.food_logs_repo import FoodLogRepository
from app.db.user_profiles_repo import UserProfileRepository
from app.domain import deficit_ledger
from app.llm.gemini_client import GeminiClient
from app.services.nutrition_context import can_skip_alcohol_today, get_remaining_snapshot
from app.services.remaining import RemainingService
from telegram_bot.access import authorized_user_id
from telegram_bot.config import BotSettings
from telegram_bot.keyboards import (
    get_activity_options_keyboard,
    get_menu_button,
    get_remaining_menu,
)
from app.logger import get_logger

logger = get_logger(__name__)

router = Router(name=__name__)


@router.callback_query(lambda c: c.data == "action:remaining")
async def callback_remaining(
    callback: CallbackQuery,
    bot_settings: BotSettings,
    remaining_service: RemainingService,
) -> None:
    user_id = authorized_user_id(callback, bot_settings)
    if user_id is None:
        await callback.answer()
        return

    await callback.answer()
    text = await remaining_service.get_remaining_text(user_id=user_id)
    await callback.message.edit_text(text, reply_markup=get_remaining_menu())


@router.callback_query(lambda c: c.data == "action:weekly_analysis")
async def callback_weekly_analysis(
    callback: CallbackQuery,
    bot_settings: BotSettings,
    remaining_service: RemainingService,
) -> None:
    user_id = authorized_user_id(callback, bot_settings)
    if user_id is None:
        await callback.answer()
        return

    await callback.answer()
    await callback.message.edit_text("Crunching your week…")
    try:
        text = await remaining_service.get_analysis_text(user_id=user_id)
    except Exception:
        logger.exception(f"Weekly analysis failed telegram_user_id={user_id}")
        await callback.message.edit_text(
            "Couldn't put together the weekly analysis. Try again later.",
            reply_markup=get_menu_button(),
        )
        return

    await callback.message.edit_text(text, reply_markup=get_menu_button())


@router.callback_query(lambda c: c.data == "overrun:deficit")
async def callback_overrun_deficit(
    callback: CallbackQuery,
    bot_settings: BotSettings,
    user_profile_repo: UserProfileRepository,
    food_logs: FoodLogRepository,
) -> None:
    user_id = authorized_user_id(callback, bot_settings)
    if user_id is None:
        await callback.answer()
        return

    await callback.answer()

    snapshot = await get_remaining_snapshot(user_id, user_profile_repo, food_logs)
    if snapshot is None:
        return

    overrun = deficit_ledger.overrun_kcal(snapshot.remaining_calories)
    per_day = deficit_ledger.spread_overrun_adjustments(overrun)
    today = datetime.now(UTC).date()
    for offset in range(1, deficit_ledger.OVERRUN_SPREAD_DAYS + 1):
        date_str = (today + timedelta(days=offset)).isoformat()
        await user_profile_repo.add_scheduled_adjustment(user_id, date=date_str, delta_kcal=per_day)

    await user_profile_repo.set_pending_overrun_choice(user_id, False)
    logger.info(f"Overrun compensated via deficit telegram_user_id={user_id} per_day={per_day:.0f}")

    await callback.message.edit_text(
        f"Sound, we'll spread it out: for the next {deficit_ledger.OVERRUN_SPREAD_DAYS} days "
        f"your budget will be {per_day:.0f} kcal lower.",
        reply_markup=get_menu_button(),
    )


@router.callback_query(lambda c: c.data == "overrun:skip_alcohol")
async def callback_overrun_skip_alcohol(
    callback: CallbackQuery,
    bot_settings: BotSettings,
    user_profile_repo: UserProfileRepository,
    food_logs: FoodLogRepository,
) -> None:
    user_id = authorized_user_id(callback, bot_settings)
    if user_id is None:
        await callback.answer()
        return

    await callback.answer()

    snapshot = await get_remaining_snapshot(user_id, user_profile_repo, food_logs)
    if snapshot is None:
        return

    profile = snapshot.profile
    if not can_skip_alcohol_today(profile):
        await callback.message.edit_text(
            "That compensation's already been used today.", reply_markup=get_menu_button()
        )
        return

    alcohol_kcal = profile.get("alcohol_kcal_per_day", 0.0)
    today = datetime.now(UTC).date().isoformat()
    await user_profile_repo.add_scheduled_adjustment(user_id, date=today, delta_kcal=-alcohol_kcal)
    await user_profile_repo.set_alcohol_skip_used(user_id, date=today)
    await user_profile_repo.set_pending_overrun_choice(user_id, False)
    logger.info(f"Overrun compensated via alcohol skip telegram_user_id={user_id} alcohol_kcal={alcohol_kcal:.0f}")

    await callback.message.edit_text(
        f"Nice one! Added your daily drinks allowance back to your budget: +{alcohol_kcal:.0f} kcal for today.",
        reply_markup=get_menu_button(),
    )


@router.callback_query(lambda c: c.data == "overrun:activity")
async def callback_overrun_activity(
    callback: CallbackQuery,
    state: FSMContext,
    bot_settings: BotSettings,
    user_profile_repo: UserProfileRepository,
    food_logs: FoodLogRepository,
    gemini_client: GeminiClient,
) -> None:
    user_id = authorized_user_id(callback, bot_settings)
    if user_id is None:
        await callback.answer()
        return

    await callback.answer()

    snapshot = await get_remaining_snapshot(user_id, user_profile_repo, food_logs)
    if snapshot is None:
        return

    overrun = deficit_ledger.overrun_kcal(snapshot.remaining_calories)

    try:
        tasks = await gemini_client.suggest_activity_tasks(user_id=user_id, target_burn_kcal=overrun)
    except Exception:
        logger.exception(f"Activity tasks request failed telegram_user_id={user_id}")
        await callback.message.edit_text(
            "Couldn't come up with any tasks. Try compensating with a deficit instead.",
            reply_markup=get_menu_button(),
        )
        return

    await state.update_data(
        activity_task_options=[
            {"code": t.code, "title": t.title, "description": t.description, "burn_kcal": t.burn_kcal}
            for t in tasks
        ]
    )
    await user_profile_repo.set_pending_overrun_choice(user_id, False)

    lines = ["<b>Pick a task:</b>\n"]
    for index, task in enumerate(tasks, start=1):
        lines.append(f"<b>{index}. {task.title}</b>\n{task.description}\n−{task.burn_kcal:.0f} kcal\n")

    button_labels = [f"{task.title} (−{task.burn_kcal:.0f} kcal)" for task in tasks]
    await callback.message.edit_text(
        "\n".join(lines), reply_markup=get_activity_options_keyboard(button_labels)
    )


@router.callback_query(F.data.startswith("activity_pick:"))
async def callback_activity_pick(
    callback: CallbackQuery,
    state: FSMContext,
    bot_settings: BotSettings,
    user_profile_repo: UserProfileRepository,
) -> None:
    user_id = authorized_user_id(callback, bot_settings)
    if user_id is None:
        await callback.answer()
        return

    index = int(callback.data.split(":", 1)[1])
    data = await state.get_data()
    options = data.get("activity_task_options", [])
    if index >= len(options):
        await callback.answer()
        return

    chosen = options[index]
    await user_profile_repo.add_active_task(
        user_id,
        {
            "code": chosen["code"],
            "title": chosen["title"],
            "description": chosen["description"],
            "burn_kcal": chosen["burn_kcal"],
            "created_at": datetime.now(UTC),
        },
    )
    await callback.answer()
    await callback.message.edit_text(
        f"Task added: <b>{chosen['title']}</b>\nIt'll sit in the menu until you mark it “Done”.",
        reply_markup=get_menu_button(),
    )
