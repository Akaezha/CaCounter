import asyncio
from collections import deque
from urllib.parse import urljoin, urlparse
from xml.etree import ElementTree

import aiohttp
from playwright.async_api import async_playwright

from Noya.models import ScrapedPage, ScrapeResult
from app.logger import get_logger

logger = get_logger(__name__)

_SKIP_EXTENSIONS = (".jpg", ".jpeg", ".png", ".gif", ".svg", ".css", ".js", ".ico", ".webp", ".zip")


def _same_domain(base: str, candidate: str) -> bool:
    return urlparse(base).netloc == urlparse(candidate).netloc


def _normalize(base_url: str, href: str) -> str | None:
    if not href or href.startswith("#") or href.startswith("mailto:") or href.startswith("tel:"):
        return None
    absolute = urljoin(base_url, href)
    parsed = urlparse(absolute)
    if parsed.scheme not in ("http", "https"):
        return None
    if any(parsed.path.lower().endswith(ext) for ext in _SKIP_EXTENSIONS):
        return None
    return absolute.split("#")[0].rstrip("/")


async def _fetch_sitemap_urls(start_url: str) -> list[str]:
    parsed = urlparse(start_url)
    sitemap_url = f"{parsed.scheme}://{parsed.netloc}/sitemap.xml"
    logger.info(f"Проверяю sitemap.xml: {sitemap_url}")
    try:
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(sitemap_url) as resp:
                if resp.status != 200:
                    logger.info(f"sitemap.xml не найден (статус {resp.status})")
                    return []
                body = await resp.text()
    except Exception as exc:
        logger.info(f"sitemap.xml недоступен: {exc}")
        return []

    try:
        root = ElementTree.fromstring(body)
    except ElementTree.ParseError as exc:
        logger.info(f"Не удалось разобрать sitemap.xml: {exc}")
        return []

    urls: list[str] = []
    for element in root.iter():
        if element.tag.endswith("loc") and element.text:
            urls.append(element.text.strip())
    logger.info(f"Найдено ссылок в sitemap.xml: {len(urls)}")
    return urls


async def scrape_site(
    start_url: str,
    *,
    max_pages: int,
    max_depth: int,
    timeout_seconds: int,
) -> ScrapeResult:
    """Deterministic structural crawl of a site with Playwright (no LLM involved).

    Collects text for every visited page and returns the full sitemap URL list
    separately, so the caller can pass it to the web_search LLM step as a
    "must-check" hint list.
    """
    logger.info(f"Начинаю обход сайта {start_url} (max_pages={max_pages}, max_depth={max_depth})")
    sitemap_urls = await _fetch_sitemap_urls(start_url)

    visited: set[str] = set()
    pages: list[ScrapedPage] = []
    queue: deque[tuple[str, int]] = deque([(start_url.rstrip("/"), 0)])

    async def _run() -> None:
        logger.info("Запускаю headless Chromium")
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            page = await browser.new_page()
            try:
                while queue and len(pages) < max_pages:
                    url, depth = queue.popleft()
                    if url in visited:
                        continue
                    visited.add(url)

                    try:
                        await page.goto(url, wait_until="networkidle", timeout=15000)
                    except Exception as exc:
                        logger.info(f"Не удалось загрузить {url}, пропускаю: {exc}")
                        continue

                    title = await page.title()
                    text = await page.evaluate(
                        "() => document.body ? document.body.innerText : ''"
                    )
                    pages.append(ScrapedPage(url=url, title=title or "", text=text or ""))
                    logger.info(
                        f"Собрана страница [{len(pages)}/{max_pages}] "
                        f"depth={depth} символов={len(text or '')} url={url}"
                    )

                    if depth >= max_depth:
                        continue

                    hrefs = await page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
                    new_links = 0
                    for href in hrefs:
                        normalized = _normalize(url, href)
                        if (
                            normalized
                            and normalized not in visited
                            and _same_domain(start_url, normalized)
                        ):
                            queue.append((normalized, depth + 1))
                            new_links += 1
                    if new_links:
                        logger.info(f"Добавлено в очередь новых ссылок: {new_links}")
            finally:
                await browser.close()
                logger.info("Chromium закрыт")

    try:
        await asyncio.wait_for(_run(), timeout=timeout_seconds)
    except asyncio.TimeoutError:
        logger.info(f"Обход {start_url} прерван по таймауту, собрано страниц: {len(pages)}")

    logger.info(f"Обход завершён: страниц={len(pages)}, ссылок из sitemap={len(sitemap_urls)}")
    return ScrapeResult(start_url=start_url, pages=pages, sitemap_urls=sitemap_urls)
