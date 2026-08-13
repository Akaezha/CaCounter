import tempfile
from pathlib import Path
from typing import Awaitable, Callable

from Noya.builder import build_workflow_json
from Noya.client import NoyaApiError, NoyaClient
from Noya.config import NoyaSettings
from Noya.db import NoyaWorkflowRepository
from Noya.gdrive import upload_knowledge_files
from Noya.llm.clients import get_shared_client
from Noya.llm.collect_business_data import collect_business_data
from Noya.llm.generate_agent_prompt import generate_agent_prompt
from Noya.llm.structure_knowledge import structure_knowledge
from Noya.logger import NoyaTelegramLogger
from Noya.models import PipelineResult
from Noya.redis_lock import NoyaWorkflowLock
from Noya.scraper import scrape_site
from Noya.xlsx_builder import build_xlsx_files
from app.logger import get_logger

logger = get_logger(__name__)

StatusCallback = Callable[[str], Awaitable[None]]


class NoyaPipelineError(Exception):
    pass


async def run_pipeline(
    *,
    uid: int,
    site_url: str,
    mgmt_key: str,
    settings: NoyaSettings,
    noya_client: NoyaClient,
    repository: NoyaWorkflowRepository,
    lock: NoyaWorkflowLock,
    tg_logger: NoyaTelegramLogger,
    on_status: StatusCallback,
) -> PipelineResult:
    acquired = await lock.acquire(uid)
    if not acquired:
        raise NoyaPipelineError("Пайплайн уже выполняется, дождитесь завершения")

    try:
        return await _run(
            uid=uid,
            site_url=site_url,
            mgmt_key=mgmt_key,
            settings=settings,
            noya_client=noya_client,
            repository=repository,
            lock=lock,
            tg_logger=tg_logger,
            on_status=on_status,
        )
    except Exception as exc:
        await tg_logger.error(
            "Noya workflow pipeline failed",
            {"uid": uid, "url": site_url, "error": str(exc)},
        )
        raise
    finally:
        await lock.release(uid)


async def _run(
    *,
    uid: int,
    site_url: str,
    mgmt_key: str,
    settings: NoyaSettings,
    noya_client: NoyaClient,
    repository: NoyaWorkflowRepository,
    lock: NoyaWorkflowLock,
    tg_logger: NoyaTelegramLogger,
    on_status: StatusCallback,
) -> PipelineResult:
    shared_llm = get_shared_client(settings)

    await lock.set_state(uid, "scraping")
    await on_status("🔍 Скрейплю сайт...")
    scrape_result = await scrape_site(
        site_url,
        max_pages=settings.scrape_max_pages,
        max_depth=settings.scrape_max_depth,
        timeout_seconds=settings.scrape_timeout_seconds,
    )

    await lock.set_state(uid, "collecting_facts")
    await on_status("🧠 Собираю факты о компании с сайта...")
    raw_facts_report = await collect_business_data(shared_llm, site_url, scrape_result)

    await lock.set_state(uid, "structuring_knowledge")
    await on_status("📊 Формирую базы знаний...")
    structured = await structure_knowledge(shared_llm, raw_facts_report)
    if not structured.tables:
        raise NoyaPipelineError("Не удалось выделить ни одной базы знаний с сайта")

    company_name = structured.company_name or site_url

    await lock.set_state(uid, "generating_agent_prompt")
    await on_status("✍️ Генерирую системный промпт агента...")
    agent_prompt = await generate_agent_prompt(shared_llm, site_url, structured.tables)

    await lock.set_state(uid, "building_files")
    await on_status("📁 Собираю xlsx-файлы баз знаний...")
    with tempfile.TemporaryDirectory(prefix="noya_wf_") as tmp_dir:
        xlsx_paths = build_xlsx_files(structured.tables, Path(tmp_dir))

        await lock.set_state(uid, "uploading_gdrive")
        await on_status("☁️ Загружаю базы на Google Drive...")
        gdrive_uploads = await upload_knowledge_files(settings, company_name, xlsx_paths)

        await lock.set_state(uid, "importing_workflow")
        await on_status("📤 Создаю воркфлоу в Noya AI...")
        workflow_json = build_workflow_json(
            company_name=company_name,
            agent_instructions=agent_prompt.instructions,
            tables=structured.tables,
        )
        imported = await noya_client.import_workflow(mgmt_key, workflow_json)
        workflow_id = imported.get("id") or imported.get("workflow_id")
        if not workflow_id:
            raise NoyaPipelineError("Noya API не вернул id воркфлоу")

        await lock.set_state(uid, "uploading_knowledge")
        await on_status("📚 Загружаю базы знаний в воркфлоу...")
        collections = await noya_client.list_knowledge_collections(mgmt_key, workflow_id)
        collections_by_name = {c["name"]: c["id"] for c in collections}

        uploaded_collection_names: list[str] = []
        for table, xlsx_path in zip(structured.tables, xlsx_paths):
            collection_id = collections_by_name.get(table.name)
            if not collection_id:
                await tg_logger.error(
                    "Knowledge collection not found after import",
                    {"table_name": table.name, "workflow_id": workflow_id},
                )
                continue
            try:
                await noya_client.upload_document(mgmt_key, workflow_id, collection_id, xlsx_path)
                uploaded_collection_names.append(table.name)
            except NoyaApiError as exc:
                await tg_logger.error(
                    "Failed to upload knowledge document",
                    {"table_name": table.name, "error": str(exc)},
                )

    await repository.save_result(
        uid=uid,
        url=site_url,
        workflow_id=workflow_id,
        company_name=company_name,
        knowledge_collections=uploaded_collection_names,
        gdrive_uploads=gdrive_uploads,
    )

    await tg_logger.info(
        "Noya workflow created",
        {
            "uid": uid,
            "url": site_url,
            "workflow_id": workflow_id,
            "company_name": company_name,
            "tables": uploaded_collection_names,
        },
    )

    return PipelineResult(
        workflow_id=workflow_id,
        company_name=company_name,
        knowledge_table_names=uploaded_collection_names,
        gdrive_uploads=gdrive_uploads,
    )
