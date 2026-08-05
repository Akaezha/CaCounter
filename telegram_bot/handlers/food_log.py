from io import BytesIO

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.config import AppSettings
from app.db.user_profiles_repo import UserProfileRepository
from app.services.food_log import FoodLogResult, FoodLogService
from app.services.nutrition_context import can_skip_alcohol_today
from telegram_bot.access import authorized_user_id
from telegram_bot.config import BotSettings
from telegram_bot.keyboards import get_fix_food_keyboard, get_menu_button, get_overrun_choice_keyboard
from telegram_bot.states import FoodCorrection
from app.logger import get_logger

logger = get_logger(__name__)

router = Router(name=__name__)


async def _reply_result(
    message: Message, result: FoodLogResult, *, user_profile_repo: UserProfileRepository
) -> None:
    if result.ask_overrun_choice:
        profile = await user_profile_repo.get_by_telegram_id(message.from_user.id)
        can_skip_alcohol = can_skip_alcohol_today(profile)
        await message.answer(
            f"{result.text}\n\n⚠️ Вы вышли за дневную норму. "
            f"На этой неделе больше активничаем или компенсируем дефицитом?",
            reply_markup=get_overrun_choice_keyboard(
                can_add_task=True, can_skip_alcohol=can_skip_alcohol
            ),
        )
        return

    await message.answer(result.text, reply_markup=get_fix_food_keyboard(result.entry_id))


@router.message(StateFilter(None), F.photo)
async def handle_food_photo(
    message: Message,
    bot: Bot,
    bot_settings: BotSettings,
    app_settings: AppSettings,
    food_log_service: FoodLogService,
    user_profile_repo: UserProfileRepository,
) -> None:
    user_id = authorized_user_id(message, bot_settings)
    if user_id is None or not message.photo:
        return

    photo = message.photo[-1]
    if photo.file_size is not None and photo.file_size > app_settings.limits.max_image_bytes:
        await message.answer("Картинка слишком большая. Максимум 10 МБ.")
        return

    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    downloaded = await bot.download(photo)
    if not isinstance(downloaded, BytesIO):
        raise RuntimeError("Telegram photo was not downloaded into memory")

    caption = (message.caption or "").strip()[: app_settings.limits.max_text_length] or None

    try:
        result = await food_log_service.process_photo(
            user_id=user_id,
            photo_bytes=downloaded.getvalue(),
            photo_file_id=photo.file_id,
            caption=caption,
        )
    except Exception:
        logger.exception(f"Food photo processing failed telegram_user_id={user_id}")
        await message.answer("Не получилось обработать фото. Попробуйте ещё раз.", reply_markup=get_menu_button())
        return

    await _reply_result(message, result, user_profile_repo=user_profile_repo)


@router.message(StateFilter(None), F.voice)
async def handle_food_voice(
    message: Message,
    bot: Bot,
    bot_settings: BotSettings,
    food_log_service: FoodLogService,
    user_profile_repo: UserProfileRepository,
) -> None:
    user_id = authorized_user_id(message, bot_settings)
    if user_id is None or not message.voice:
        return

    if message.voice.duration > 120:
        await message.answer("Голосовое слишком длинное. Максимум 2 минуты.")
        return

    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    downloaded = await bot.download(message.voice)
    if not isinstance(downloaded, BytesIO):
        raise RuntimeError("Telegram voice message was not downloaded into memory")

    try:
        result = await food_log_service.process_voice(
            user_id=user_id,
            voice_bytes=downloaded.getvalue(),
            voice_file_id=message.voice.file_id,
        )
    except Exception:
        logger.exception(f"Food voice processing failed telegram_user_id={user_id}")
        await message.answer("Не получилось обработать голосовое. Попробуйте ещё раз.", reply_markup=get_menu_button())
        return

    await _reply_result(message, result, user_profile_repo=user_profile_repo)


@router.message(StateFilter(None), F.text, ~F.text.startswith("/"))
async def handle_food_text(
    message: Message,
    bot: Bot,
    bot_settings: BotSettings,
    app_settings: AppSettings,
    food_log_service: FoodLogService,
    user_profile_repo: UserProfileRepository,
) -> None:
    user_id = authorized_user_id(message, bot_settings)
    if user_id is None or message.text is None:
        return

    text = message.text.strip()
    if not text:
        return
    if len(text) > app_settings.limits.max_text_length:
        await message.answer(
            f"Текст слишком длинный. Максимум {app_settings.limits.max_text_length} символов."
        )
        return

    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)

    try:
        result = await food_log_service.process_text(user_id=user_id, text=text)
    except Exception:
        logger.exception(f"Food text processing failed telegram_user_id={user_id}")
        await message.answer("Не получилось обработать сообщение. Попробуйте ещё раз.", reply_markup=get_menu_button())
        return

    await _reply_result(message, result, user_profile_repo=user_profile_repo)


@router.callback_query(lambda c: c.data.startswith("fix_food:"))
async def callback_fix_food(callback: CallbackQuery, state: FSMContext, bot_settings: BotSettings) -> None:
    if authorized_user_id(callback, bot_settings) is None:
        await callback.answer()
        return

    entry_id = callback.data.split(":", 1)[1]
    await state.set_state(FoodCorrection.waiting_for_correction)
    await state.update_data(entry_id=entry_id)
    await callback.answer()
    await callback.message.edit_text("Опишите, что это было на самом деле:")


@router.message(FoodCorrection.waiting_for_correction, F.text)
async def handle_food_correction(
    message: Message,
    state: FSMContext,
    bot_settings: BotSettings,
    food_log_service: FoodLogService,
) -> None:
    user_id = authorized_user_id(message, bot_settings)
    if user_id is None or message.text is None:
        return

    data = await state.get_data()
    entry_id = data.get("entry_id")
    if not entry_id:
        await state.clear()
        return

    try:
        text = await food_log_service.process_correction(
            user_id=user_id, entry_id=entry_id, text=message.text.strip()
        )
    except Exception:
        logger.exception(f"Food correction failed telegram_user_id={user_id}")
        await message.answer("Не получилось исправить запись. Попробуйте ещё раз.", reply_markup=get_menu_button())
        return

    await state.clear()
    await message.answer(f"Исправлено:\n\n{text}", reply_markup=get_fix_food_keyboard(entry_id))


@router.message(FoodCorrection.waiting_for_correction, F.voice)
async def handle_food_correction_voice(
    message: Message,
    bot: Bot,
    state: FSMContext,
    bot_settings: BotSettings,
    food_log_service: FoodLogService,
) -> None:
    user_id = authorized_user_id(message, bot_settings)
    if user_id is None or not message.voice:
        return

    if message.voice.duration > 120:
        await message.answer("Голосовое слишком длинное. Максимум 2 минуты.")
        return

    data = await state.get_data()
    entry_id = data.get("entry_id")
    if not entry_id:
        await state.clear()
        return

    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    downloaded = await bot.download(message.voice)
    if not isinstance(downloaded, BytesIO):
        raise RuntimeError("Telegram voice message was not downloaded into memory")

    try:
        text = await food_log_service.process_correction_voice(
            user_id=user_id, entry_id=entry_id, voice_bytes=downloaded.getvalue()
        )
    except Exception:
        logger.exception(f"Food correction (voice) failed telegram_user_id={user_id}")
        await message.answer("Не получилось исправить запись. Попробуйте ещё раз.", reply_markup=get_menu_button())
        return

    await state.clear()
    await message.answer(f"Исправлено:\n\n{text}", reply_markup=get_fix_food_keyboard(entry_id))
