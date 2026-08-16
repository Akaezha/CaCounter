from io import BytesIO

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.services.coach import CoachService
from telegram_bot.access import authorized_user_id
from telegram_bot.config import BotSettings
from telegram_bot.keyboards import get_menu_button
from telegram_bot.states import CoachDialog
from app.logger import get_logger

logger = get_logger(__name__)

router = Router(name=__name__)


@router.callback_query(lambda c: c.data == "action:coach")
async def callback_coach(
    callback: CallbackQuery, state: FSMContext, bot_settings: BotSettings
) -> None:
    if authorized_user_id(callback, bot_settings) is None:
        await callback.answer()
        return

    await state.set_state(CoachDialog.waiting_for_ingredients)
    await callback.answer()
    await callback.message.edit_text(
        "What have you got in? Type it out, send a photo or video of your fridge, "
        "or a voice note — we'll find a recipe that fits what's left of today's macros.",
        reply_markup=get_menu_button(),
    )


@router.message(CoachDialog.waiting_for_ingredients, F.text)
async def handle_ingredients_text(
    message: Message,
    bot: Bot,
    state: FSMContext,
    bot_settings: BotSettings,
    coach_service: CoachService,
) -> None:
    user_id = authorized_user_id(message, bot_settings)
    if user_id is None or message.text is None:
        return

    ingredients_text = message.text.strip()
    if not ingredients_text:
        return

    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    await _reply_recipes(message, state, user_id, ingredients_text, coach_service)


@router.message(CoachDialog.waiting_for_ingredients, F.photo)
async def handle_ingredients_photo(
    message: Message,
    bot: Bot,
    state: FSMContext,
    bot_settings: BotSettings,
    coach_service: CoachService,
) -> None:
    user_id = authorized_user_id(message, bot_settings)
    if user_id is None or not message.photo:
        return

    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    downloaded = await bot.download(message.photo[-1])
    if not isinstance(downloaded, BytesIO):
        raise RuntimeError("Telegram photo was not downloaded into memory")

    try:
        ingredients_text = await coach_service.list_ingredients_from_photo(
            user_id=user_id, photo_bytes=downloaded.getvalue()
        )
    except Exception:
        logger.exception(f"Ingredient recognition (photo) failed telegram_user_id={user_id}")
        await message.answer("Couldn't spot the ingredients in that photo. Give it another go.", reply_markup=get_menu_button())
        return

    await _reply_recipes(message, state, user_id, ingredients_text, coach_service)


@router.message(CoachDialog.waiting_for_ingredients, F.video)
async def handle_ingredients_video(
    message: Message,
    bot: Bot,
    state: FSMContext,
    bot_settings: BotSettings,
    coach_service: CoachService,
) -> None:
    user_id = authorized_user_id(message, bot_settings)
    if user_id is None or not message.video:
        return

    if message.video.duration > 60:
        await message.answer("That video's too long. 60 seconds max.")
        return

    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    downloaded = await bot.download(message.video)
    if not isinstance(downloaded, BytesIO):
        raise RuntimeError("Telegram video was not downloaded into memory")

    try:
        ingredients_text = await coach_service.list_ingredients_from_video(
            user_id=user_id, video_bytes=downloaded.getvalue()
        )
    except Exception:
        logger.exception(f"Ingredient recognition (video) failed telegram_user_id={user_id}")
        await message.answer("Couldn't spot the ingredients in that video. Give it another go.", reply_markup=get_menu_button())
        return

    await _reply_recipes(message, state, user_id, ingredients_text, coach_service)


@router.message(CoachDialog.waiting_for_ingredients, F.video_note)
async def handle_ingredients_video_note(
    message: Message,
    bot: Bot,
    state: FSMContext,
    bot_settings: BotSettings,
    coach_service: CoachService,
) -> None:
    user_id = authorized_user_id(message, bot_settings)
    if user_id is None or not message.video_note:
        return

    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    downloaded = await bot.download(message.video_note)
    if not isinstance(downloaded, BytesIO):
        raise RuntimeError("Telegram video note was not downloaded into memory")

    try:
        ingredients_text = await coach_service.list_ingredients_from_video(
            user_id=user_id, video_bytes=downloaded.getvalue()
        )
    except Exception:
        logger.exception(f"Ingredient recognition (video note) failed telegram_user_id={user_id}")
        await message.answer("Couldn't spot the ingredients in that video note. Give it another go.", reply_markup=get_menu_button())
        return

    await _reply_recipes(message, state, user_id, ingredients_text, coach_service)


@router.message(CoachDialog.waiting_for_ingredients, F.voice)
async def handle_ingredients_voice(
    message: Message,
    bot: Bot,
    state: FSMContext,
    bot_settings: BotSettings,
    coach_service: CoachService,
) -> None:
    user_id = authorized_user_id(message, bot_settings)
    if user_id is None or not message.voice:
        return

    if message.voice.duration > 120:
        await message.answer("That voice note's too long. 2 minutes max.")
        return

    await bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    downloaded = await bot.download(message.voice)
    if not isinstance(downloaded, BytesIO):
        raise RuntimeError("Telegram voice message was not downloaded into memory")

    try:
        ingredients_text = await coach_service.list_ingredients_from_voice(
            user_id=user_id, voice_bytes=downloaded.getvalue()
        )
    except Exception:
        logger.exception(f"Ingredient recognition (voice) failed telegram_user_id={user_id}")
        await message.answer("Couldn't spot the ingredients in that voice note. Give it another go.", reply_markup=get_menu_button())
        return

    await _reply_recipes(message, state, user_id, ingredients_text, coach_service)


async def _reply_recipes(
    message: Message,
    state: FSMContext,
    user_id: int,
    ingredients_text: str,
    coach_service: CoachService,
) -> None:
    try:
        answer = await coach_service.suggest_recipes(user_id=user_id, ingredients_text=ingredients_text)
    except Exception:
        logger.exception(f"Recipe suggestion failed telegram_user_id={user_id}")
        await message.answer("Couldn't put a recipe together. Give it another go.", reply_markup=get_menu_button())
        return

    await state.clear()
    await message.answer(answer, reply_markup=get_menu_button())


@router.message(CoachDialog.waiting_for_ingredients)
async def handle_ingredients_invalid(message: Message) -> None:
    await message.answer(
        "Send us the ingredients as text, a photo, a video, or a voice note.",
        reply_markup=get_menu_button(),
    )
