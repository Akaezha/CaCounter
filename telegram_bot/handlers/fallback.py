from aiogram import Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from telegram_bot.keyboards import get_main_menu
from app.logger import get_logger

logger = get_logger(__name__)

router = Router(name=__name__)


@router.callback_query()
async def handle_unmatched_callback(callback: CallbackQuery, state: FSMContext) -> None:
    current_state = await state.get_state()
    logger.warning(
        f"Unmatched callback telegram_user_id={callback.from_user.id if callback.from_user else None} "
        f"data={callback.data!r} fsm_state={current_state!r}"
    )
    await callback.answer("Эта кнопка уже неактуальна, откройте меню заново.", show_alert=True)
    if callback.message:
        await callback.message.answer("Выберите действие:", reply_markup=get_main_menu())


@router.message()
async def handle_unmatched_message(message: Message, state: FSMContext) -> None:
    current_state = await state.get_state()
    logger.warning(
        f"Unmatched message telegram_user_id={message.from_user.id if message.from_user else None} "
        f"content_type={message.content_type!r} fsm_state={current_state!r}"
    )
    await message.answer("Не понял сообщение. Выберите действие:", reply_markup=get_main_menu())
