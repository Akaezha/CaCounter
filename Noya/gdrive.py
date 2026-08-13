import asyncio
from datetime import datetime, timezone
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from Noya.config import NoyaSettings
from Noya.models import GDriveUpload
from app.logger import get_logger

logger = get_logger(__name__)

SCOPES = ["https://www.googleapis.com/auth/drive"]
_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _load_credentials(settings: NoyaSettings) -> Credentials:
    """Loads the OAuth token saved once via Noya/scripts/gdrive_auth.py and
    refreshes it in place if the access token has expired. The refresh token
    itself does not expire under normal use, so this never requires a new
    interactive login.
    """
    token_path = Path(settings.gdrive_oauth_token_path)
    if not token_path.exists():
        raise RuntimeError(
            f"Google Drive OAuth token not found at {token_path}. "
            "Run `python -m Noya.scripts.gdrive_auth` once to create it."
        )

    credentials = Credentials.from_authorized_user_file(str(token_path), SCOPES)
    if credentials.expired and credentials.refresh_token:
        logger.info("OAuth-токен истёк, обновляю")
        credentials.refresh(Request())
        token_path.write_text(credentials.to_json(), encoding="utf-8")
        logger.info("OAuth-токен обновлён и сохранён")

    return credentials


def _build_drive_service(settings: NoyaSettings):
    credentials = _load_credentials(settings)
    return build("drive", "v3", credentials=credentials, cache_discovery=False)


def _create_subfolder_sync(settings: NoyaSettings, company_name: str) -> str:
    service = _build_drive_service(settings)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    folder_name = f"{company_name}_{timestamp}"
    folder_metadata = {
        "name": folder_name,
        "mimeType": "application/vnd.google-apps.folder",
        "parents": [settings.gdrive_parent_folder_id],
    }
    folder = service.files().create(body=folder_metadata, fields="id").execute()
    logger.info(f"Создана папка на Google Drive: {folder_name} (id={folder['id']})")
    return folder["id"]


def _upload_file_sync(settings: NoyaSettings, folder_id: str, file_path: Path) -> GDriveUpload:
    service = _build_drive_service(settings)
    file_metadata = {"name": file_path.name, "parents": [folder_id]}
    media = MediaFileUpload(str(file_path), mimetype=_XLSX_MIME, resumable=False)
    uploaded = (
        service.files()
        .create(body=file_metadata, media_body=media, fields="id, webViewLink")
        .execute()
    )
    return GDriveUpload(file_name=file_path.name, web_view_link=uploaded.get("webViewLink", ""))


async def upload_knowledge_files(
    settings: NoyaSettings,
    company_name: str,
    file_paths: list[Path],
) -> list[GDriveUpload]:
    """Creates a fresh subfolder per pipeline run inside the user's own Drive
    parent folder (via OAuth, using the personal Google account — no paid
    Workspace/service-account storage needed), uploads every xlsx file, and
    returns their webViewLink URLs for the final Telegram report.
    """
    logger.info(f"Загружаю {len(file_paths)} файлов на Google Drive для «{company_name}»")
    loop = asyncio.get_running_loop()
    folder_id = await loop.run_in_executor(None, _create_subfolder_sync, settings, company_name)

    uploads: list[GDriveUpload] = []
    for file_path in file_paths:
        upload = await loop.run_in_executor(None, _upload_file_sync, settings, folder_id, file_path)
        uploads.append(upload)
        logger.info(f"Загружен файл на Drive [{len(uploads)}/{len(file_paths)}]: {file_path.name}")

    logger.info(f"Загрузка на Google Drive завершена, файлов={len(uploads)}")
    return uploads
