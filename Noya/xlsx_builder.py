from pathlib import Path

from openpyxl import Workbook

from Noya.models import KnowledgeTable
from app.logger import get_logger

logger = get_logger(__name__)


def build_xlsx_files(tables: list[KnowledgeTable], output_dir: Path) -> list[Path]:
    """Pure code, no LLM: serializes structured knowledge tables into .xlsx files.

    One file per table, named exactly `<table.name>.xlsx`, single sheet, first row
    is the column headers, one row per object — matching the Noya knowledge-document
    upload contract (multipart file, filename becomes the document name).
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    file_paths: list[Path] = []

    for table in tables:
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = table.name[:31]  # Excel sheet name limit

        sheet.append(table.columns)
        for row in table.rows:
            sheet.append(row.cells)

        file_path = output_dir / f"{table.name}.xlsx"
        workbook.save(file_path)
        file_paths.append(file_path)
        logger.info(f"Собран xlsx: {file_path.name} (строк={len(table.rows)})")

    logger.info(f"Всего собрано xlsx-файлов: {len(file_paths)}")
    return file_paths
