from datetime import datetime, timezone

from pymongo.asynchronous.collection import AsyncCollection

from Noya.models import GDriveUpload
from app.logger import get_logger

logger = get_logger(__name__)


class NoyaWorkflowRepository:
    def __init__(self, collection: AsyncCollection) -> None:
        self._collection = collection

    async def save_result(
        self,
        *,
        uid: int,
        url: str,
        workflow_id: str,
        company_name: str,
        knowledge_collections: list[str],
        gdrive_uploads: list[GDriveUpload],
    ) -> None:
        logger.info(f"Сохраняю результат в Mongo: uid={uid}, workflow_id={workflow_id}")
        await self._collection.insert_one(
            {
                "uid": uid,
                "url": url,
                "workflow_id": workflow_id,
                "company_name": company_name,
                "knowledge_collections": knowledge_collections,
                "gdrive_uploads": [upload.model_dump() for upload in gdrive_uploads],
                "created_at": datetime.now(timezone.utc),
            }
        )
        logger.info(f"Результат сохранён в Mongo: uid={uid}, workflow_id={workflow_id}")
