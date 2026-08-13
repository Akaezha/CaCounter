from openai import AsyncOpenAI

from Noya.llm.prompts.generate_agent_prompt import GENERATE_AGENT_PROMPT_PROMPT
from Noya.models import AgentPromptResult, KnowledgeTable
from app.logger import get_logger

logger = get_logger(__name__)

_MODEL = "gpt-5.1"


def _describe_tables(tables: list[KnowledgeTable]) -> str:
    lines = []
    for table in tables:
        lines.append(f"### {table.name}")
        lines.append(f"Description: {table.description}")
        lines.append(f"Search prompt: {table.search_prompt}")
        lines.append("")
    return "\n".join(lines)


async def generate_agent_prompt(
    client: AsyncOpenAI,
    site_url: str,
    tables: list[KnowledgeTable],
) -> AgentPromptResult:
    """Step C: generates the final Russian system prompt for the Noya agent.

    Receives only table descriptions/search_prompt (not raw data) — the prompt must
    never contain facts, only logic and style.
    """
    logger.info(f"LLM шаг C: генерирую системный промпт агента, модель={_MODEL}, таблиц на входе={len(tables)}")
    user_message = f"Website: {site_url}\n\nKnowledge tables created for this company:\n\n{_describe_tables(tables)}"

    response = await client.responses.parse(
        model=_MODEL,
        instructions=GENERATE_AGENT_PROMPT_PROMPT,
        input=user_message,
        text_format=AgentPromptResult,
    )
    result = response.output_parsed

    logger.info(f"LLM шаг C завершён: длина промпта символов={len(result.instructions)}")
    return result
