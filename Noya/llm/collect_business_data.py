from openai import AsyncOpenAI

from Noya.llm.prompts.collect_business_data import COLLECT_BUSINESS_DATA_PROMPT
from Noya.models import ScrapeResult
from app.logger import get_logger

logger = get_logger(__name__)

_MODEL = "gpt-5.1"
_MAX_MUST_CHECK_URLS = 80


def _build_user_message(site_url: str, scrape_result: ScrapeResult) -> str:
    must_check = list(dict.fromkeys(scrape_result.sitemap_urls + [p.url for p in scrape_result.pages]))
    must_check = must_check[:_MAX_MUST_CHECK_URLS]
    urls_block = "\n".join(f"- {url}" for url in must_check)
    return (
        f"Website: {site_url}\n\n"
        f"URLs that MUST be explicitly checked (from sitemap and a crawler pass):\n{urls_block}"
    )


async def collect_business_data(
    client: AsyncOpenAI,
    site_url: str,
    scrape_result: ScrapeResult,
) -> str:
    """Step A: web_search-driven fact collection. Returns free-form Russian-language text.

    web_search_preview cannot be combined with structured output (response_format) in the
    same call, so this step intentionally returns plain text — structuring happens in
    Noya.llm.structure_knowledge (step B).
    """
    user_message = _build_user_message(site_url, scrape_result)
    must_check_count = min(
        len(dict.fromkeys(scrape_result.sitemap_urls + [p.url for p in scrape_result.pages])),
        _MAX_MUST_CHECK_URLS,
    )
    logger.info(
        f"LLM шаг A: сбор фактов через web_search, модель={_MODEL}, "
        f"обязательных URL={must_check_count}"
    )

    response = await client.responses.create(
        model=_MODEL,
        tools=[{"type": "web_search_preview"}],
        instructions=COLLECT_BUSINESS_DATA_PROMPT,
        input=user_message,
    )

    result_text = response.output_text
    logger.info(f"LLM шаг A завершён: получено символов={len(result_text)}")
    return result_text
