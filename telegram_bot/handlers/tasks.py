from datetime import UTC, datetime

from aiogram import F, Router
from aiogram.types import CallbackQuery

from app.db.user_profiles_repo import UserProfileRepository
from telegram_bot.access import authorized_user_id
from telegram_bot.config import BotSettings
from telegram_bot.keyboards import get_main_menu, get_task_card_keyboard
from app.logger import get_logger

logger = get_logger(__name__)

router = Router(name=__name__)


@router.callback_query(F.data.startswith("task:"))
async def callback_task_card(
    callback: CallbackQuery,
    bot_settings: BotSettings,
    user_profile_repo: UserProfileRepository,
) -> None:
    user_id = authorized_user_id(callback, bot_settings)
    if user_id is None:
        await callback.answer()
        return

    code = callback.data.split(":", 1)[1]
    profile = await user_profile_repo.get_by_telegram_id(user_id)
    task = next((t for t in (profile or {}).get("active_tasks", []) if t.get("code") == code), None)
    if task is None:
        await callback.answer("That task isn't around anymore.", show_alert=True)
        return

    await callback.answer()
    await callback.message.edit_text(
        f"<b>{task['title']}</b>\n\n{task['description']}\n\n−{task['burn_kcal']:.0f} kcal",
        reply_markup=get_task_card_keyboard(code),
    )


@router.callback_query(F.data.startswith("task_done:"))
async def callback_task_done(
    callback: CallbackQuery,
    bot_settings: BotSettings,
    user_profile_repo: UserProfileRepository,
) -> None:
    user_id = authorized_user_id(callback, bot_settings)
    if user_id is None:
        await callback.answer()
        return

    code = callback.data.split(":", 1)[1]
    task = await user_profile_repo.remove_active_task(user_id, code)
    if task is None:
        await callback.answer("That task isn't around anymore.", show_alert=True)
        return

    today = datetime.now(UTC).date().isoformat()
    await user_profile_repo.add_scheduled_adjustment(
        user_id, date=today, delta_kcal=-task["burn_kcal"]
    )
    logger.info(f"Activity task completed telegram_user_id={user_id} code={code}")

    await callback.answer("Sorted! 🎉")
    profile = await user_profile_repo.get_by_telegram_id(user_id)
    await callback.message.edit_text(
        f"Nice one, “{task['title']}” done — added {task['burn_kcal']:.0f} kcal back to today's budget.",
        reply_markup=get_main_menu(profile.get("active_tasks", [])),
    )
