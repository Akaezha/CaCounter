import asyncio
from pathlib import Path

import aiohttp

from Noya.config import NoyaSettings
from app.logger import get_logger

logger = get_logger(__name__)

_MAX_RETRIES = 3
_RETRY_BACKOFF_SECONDS = 2


class NoyaApiError(Exception):
    pass


class NoyaClient:
    """Thin wrapper over the Noya Management API.

    The management key is per-client (per business) and is supplied by the user
    in the Telegram chat dialog together with the site URL, so it is passed into
    every call rather than stored on the client instance.
    """

    def __init__(self, settings: NoyaSettings) -> None:
        self._base_url = settings.noya_base_url.rstrip("/")

    def _headers(self, mgmt_key: str, workflow_id: str | None = None) -> dict:
        headers = {"Authorization": f"Bearer {mgmt_key}"}
        if workflow_id:
            headers["X-Workflow-Id"] = workflow_id
        return headers

    async def import_workflow(self, mgmt_key: str, workflow_json: dict) -> dict:
        return await self._request_json(
            "POST", "/api/workflows/import", mgmt_key, json_body=workflow_json
        )

    async def list_workflows(self, mgmt_key: str) -> list[dict]:
        return await self._request_json("GET", "/api/workflows", mgmt_key)

    async def list_knowledge_collections(self, mgmt_key: str, workflow_id: str) -> list[dict]:
        return await self._request_json(
            "GET", "/api/knowledge/collections", mgmt_key, workflow_id=workflow_id
        )

    async def upload_document(
        self, mgmt_key: str, workflow_id: str, collection_id: str, file_path: Path
    ) -> dict:
        url = f"{self._base_url}/api/knowledge/documents"
        logger.info(f"Noya API: загружаю документ {file_path.name} в коллекцию {collection_id}")
        for attempt in range(1, _MAX_RETRIES + 1):
            data = aiohttp.FormData()
            data.add_field("collection_id", collection_id)
            data.add_field(
                "file",
                file_path.read_bytes(),
                filename=file_path.name,
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    url, data=data, headers=self._headers(mgmt_key, workflow_id)
                ) as resp:
                    if resp.status in (429, 503) and attempt < _MAX_RETRIES:
                        logger.warning(f"Noya upload_document: статус {resp.status}, повтор {attempt}/{_MAX_RETRIES}")
                        await asyncio.sleep(_RETRY_BACKOFF_SECONDS * attempt)
                        continue
                    if resp.status >= 400:
                        body = await resp.text()
                        raise NoyaApiError(f"upload_document failed: {resp.status} {body}")
                    result = await resp.json()
                    logger.info(f"Noya API: документ {file_path.name} загружен, статус={result.get('status')}")
                    return result
        raise NoyaApiError("upload_document failed after retries")

    async def _request_json(
        self,
        method: str,
        path: str,
        mgmt_key: str,
        *,
        json_body: dict | None = None,
        workflow_id: str | None = None,
    ) -> dict:
        url = f"{self._base_url}{path}"
        logger.info(f"Noya API: {method} {path}")
        for attempt in range(1, _MAX_RETRIES + 1):
            async with aiohttp.ClientSession() as session:
                async with session.request(
                    method, url, json=json_body, headers=self._headers(mgmt_key, workflow_id)
                ) as resp:
                    if resp.status in (429, 503) and attempt < _MAX_RETRIES:
                        logger.warning(f"Noya {method} {path}: статус {resp.status}, повтор {attempt}/{_MAX_RETRIES}")
                        await asyncio.sleep(_RETRY_BACKOFF_SECONDS * attempt)
                        continue
                    if resp.status >= 400:
                        body = await resp.text()
                        raise NoyaApiError(f"{method} {path} failed: {resp.status} {body}")
                    result = await resp.json()
                    logger.info(f"Noya API: {method} {path} успешно, статус={resp.status}")
                    return result
        raise NoyaApiError(f"{method} {path} failed after retries")
