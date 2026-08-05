from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.db.food_logs_repo import FoodLogRepository
from app.db.user_profiles_repo import UserProfileRepository
from telegram_bot.access import authorized_user_id
from telegram_bot.config import BotSettings
from telegram_bot.keyboards import get_main_menu
from app.logger import get_logger

logger = get_logger(__name__)

router = Router(name=__name__)


async def _active_tasks(user_id: int, user_profile_repo: UserProfileRepository) -> list[dict]:
    profile = await user_profile_repo.get_by_telegram_id(user_id)
    return (profile or {}).get("active_tasks", [])


@router.message(CommandStart())
async def cmd_start(
    message: Message,
    state: FSMContext,
    bot_settings: BotSettings,
    user_profile_repo: UserProfileRepository,
) -> None:
    user_id = authorized_user_id(message, bot_settings)
    if user_id is None:
        return
    await state.clear()
    tasks = await _active_tasks(user_id, user_profile_repo)
    await message.answer("Выберите действие:", reply_markup=get_main_menu(tasks))


@router.message(Command("reset_all"))
async def cmd_reset_all(
    message: Message,
    state: FSMContext,
    bot_settings: BotSettings,
    user_profile_repo: UserProfileRepository,
    food_logs: FoodLogRepository,
) -> None:
    user_id = authorized_user_id(message, bot_settings)
    if user_id is None:
        return

    await state.clear()
    await user_profile_repo.delete_by_telegram_id(user_id)
    await food_logs.delete_by_telegram_id(user_id)
    logger.info(f"User data fully reset telegram_user_id={user_id}")

    await message.answer(
        "Все ваши данные удалены. Начинаем заново — жмите /start.",
        reply_markup=get_main_menu([]),
    )


@router.callback_query(lambda c: c.data == "action:menu")
async def callback_menu(
    callback: CallbackQuery,
    state: FSMContext,
    bot_settings: BotSettings,
    user_profile_repo: UserProfileRepository,
) -> None:
    user_id = authorized_user_id(callback, bot_settings)
    if user_id is None:
        await callback.answer()
        return
    await state.clear()
    await callback.answer()
    tasks = await _active_tasks(user_id, user_profile_repo)
    await callback.message.edit_text("Выберите действие:", reply_markup=get_main_menu(tasks))
