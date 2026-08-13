from openai import AsyncOpenAI

from Noya.llm.prompts.structure_knowledge import STRUCTURE_KNOWLEDGE_PROMPT
from Noya.models import StructuredKnowledge
from app.logger import get_logger

logger = get_logger(__name__)

_MODEL = "gpt-5.1"


async def structure_knowledge(client: AsyncOpenAI, raw_facts_report: str) -> StructuredKnowledge:
    """Step B: turns the free-form facts report from step A into strict knowledge tables.

    No web_search here — pure structured output over already-collected text.
    """
    logger.info(f"LLM шаг B: структурирую базы знаний, модель={_MODEL}, вход символов={len(raw_facts_report)}")

    response = await client.responses.parse(
        model=_MODEL,
        instructions=STRUCTURE_KNOWLEDGE_PROMPT,
        input=raw_facts_report,
        text_format=StructuredKnowledge,
    )
    result = response.output_parsed

    logger.info(f"LLM шаг B завершён: компания={result.company_name!r}, таблиц={len(result.tables)}")
    for table in result.tables:
        logger.info(f"  таблица {table.name}: колонок={len(table.columns)}, строк={len(table.rows)}")
    if result.unresolved_notes:
        logger.info(f"Неподтверждённые данные: {result.unresolved_notes}")

    return result
