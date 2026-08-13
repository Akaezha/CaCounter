from aiogram import Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from Noya.access import authorized_noya_chat
from Noya.client import NoyaClient
from Noya.config import NoyaSettings
from Noya.db import NoyaWorkflowRepository
from Noya.logger import NoyaTelegramLogger
from Noya.pipeline import NoyaPipelineError, run_pipeline
from Noya.redis_lock import NoyaWorkflowLock
from Noya.states import WorkflowStates
from app.logger import get_logger

logger = get_logger(__name__)

router = Router(name=__name__)


@router.message(Command("workflow"))
async def cmd_workflow(
    message: Message,
    state: FSMContext,
    noya_settings: NoyaSettings,
) -> None:
    chat_id = authorized_noya_chat(message, noya_settings)
    if chat_id is None:
        return

    await state.set_state(WorkflowStates.waiting_for_url)
    await message.answer("Пришлите URL сайта клиента")


@router.message(WorkflowStates.waiting_for_url)
async def on_url_received(
    message: Message,
    state: FSMContext,
    noya_settings: NoyaSettings,
) -> None:
    chat_id = authorized_noya_chat(message, noya_settings)
    if chat_id is None:
        return

    site_url = (message.text or "").strip()
    if not site_url:
        await message.answer("Нужен непустой URL. Пришлите ссылку на сайт клиента")
        return

    await state.update_data(site_url=site_url)
    await state.set_state(WorkflowStates.waiting_for_mgmt_key)
    await message.answer("Пришлите Noya Management API ключ этого клиента (nk_live_...)")


@router.message(WorkflowStates.waiting_for_mgmt_key)
async def on_mgmt_key_received(
    message: Message,
    state: FSMContext,
    noya_settings: NoyaSettings,
    noya_client: NoyaClient,
    noya_repository: NoyaWorkflowRepository,
    noya_lock: NoyaWorkflowLock,
    noya_tg_logger: NoyaTelegramLogger,
) -> None:
    chat_id = authorized_noya_chat(message, noya_settings)
    if chat_id is None:
        return

    mgmt_key = (message.text or "").strip()
    if not mgmt_key:
        await message.answer("Нужен непустой ключ. Пришлите Noya Management API ключ")
        return

    data = await state.get_data()
    site_url = data.get("site_url")
    await state.clear()

    if not site_url:
        await message.answer("Не нашёл URL сайта, начните заново командой /workflow")
        return

    async def on_status(text: str) -> None:
        await message.answer(text)

    try:
        result = await run_pipeline(
            uid=chat_id,
            site_url=site_url,
            mgmt_key=mgmt_key,
            settings=noya_settings,
            noya_client=noya_client,
            repository=noya_repository,
            lock=noya_lock,
            tg_logger=noya_tg_logger,
            on_status=on_status,
        )
    except NoyaPipelineError as exc:
        await message.answer(f"⚠️ {exc}")
        return
    except Exception:
        logger.exception(f"Noya workflow pipeline crashed for chat_id={chat_id} url={site_url}")
        await message.answer("❌ Не удалось построить воркфлоу, детали отправлены в лог")
        return

    links_block = "\n".join(
        f"• {upload.file_name}: {upload.web_view_link}" for upload in result.gdrive_uploads
    )
    await message.answer(
        "✅ Воркфлоу создан\n\n"
        f"Компания: {result.company_name}\n"
        f"Workflow ID: {result.workflow_id}\n"
        f"Базы знаний: {', '.join(result.knowledge_table_names) or 'нет'}\n\n"
        f"Файлы на Google Drive:\n{links_block or 'нет'}"
    )
