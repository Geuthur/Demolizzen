"""Reads the public pages of a Wiki.js 3 wiki as plain text.

Wiki.js lists its public pages in ``sitemap.xml`` and delivers every page with
its text inside ``<div id="wiki-prerender"><main>``, so no account is needed
and nothing a guest cannot see can end up here.
"""

# Standard Library
import asyncio
import logging
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urlsplit
from xml.etree import ElementTree

# Third Party
import aiohttp

logger = logging.getLogger(__name__)

REFRESH_SECONDS = 3600
RETRY_SECONDS = 60
MAX_PAGES = 100
MAX_CHARS = 250_000
_TIMEOUT = aiohttp.ClientTimeout(total=20)
_PARALLEL = 4
_BLOCKS = frozenset(
    "p li tr div br h1 h2 h3 h4 h5 h6 blockquote pre table ul ol".split()
)
_SKIPPED = frozenset(("script", "style"))
_VOID = frozenset("area base br col embed hr img input link meta source wbr".split())

_clock = time.monotonic


@dataclass(frozen=True)
class Page:
    """One wiki page: where it is and what it says."""

    url: str
    text: str


class _PageText(HTMLParser):
    """Collects the text of ``<main>`` inside ``#wiki-prerender``."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._prerender = False
        self._main = 0
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if dict(attrs).get("id") == "wiki-prerender":
            self._prerender = True
        if tag == "main" and (self._prerender or self._main):
            self._main += 1
        if tag in _SKIPPED:
            self._skip += 1
        if tag in _BLOCKS:
            self.parts.append("\n")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == "main" and self._main:
            self._main -= 1
            self._prerender = self._main > 0
        if tag in _SKIPPED and self._skip:
            self._skip -= 1
        if tag in _BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._main and not self._skip:
            self.parts.append(data)


def page_text(html: str) -> str:
    """The readable text of a page, one block per line."""
    parser = _PageText()
    parser.feed(html)
    parser.close()
    lines = (" ".join(line.split()) for line in "".join(parser.parts).split("\n"))
    return "\n".join(line for line in lines if line)


def page_urls(sitemap: str, base_url: str) -> list[str]:
    """The page addresses in a sitemap, sorted, limited to the wiki itself."""
    root = ElementTree.fromstring(sitemap)
    host = urlsplit(base_url).netloc
    found = {
        (node.text or "").strip()
        for node in root.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")
    }
    return sorted(
        url
        for url in found
        if urlsplit(url).scheme == "https" and urlsplit(url).netloc == host
    )[:MAX_PAGES]


class Wiki:
    """The pages of one wiki, read again when they are older than an hour."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self._pages: dict[str, Page] = {}
        self._due = 0.0
        self._lock = asyncio.Lock()

    async def pages(self, session: aiohttp.ClientSession) -> list[Page]:
        """All pages in a fixed order; the last known ones if the wiki is down.

        The order matters: Claude's prompt cache only works while the text in
        front of the question stays the same.
        """
        async with self._lock:
            if _clock() >= self._due:
                await self._refresh(session)
            return [self._pages[url] for url in sorted(self._pages)]

    async def _refresh(self, session: aiohttp.ClientSession) -> None:
        try:
            urls = page_urls(
                await self._get(session, f"{self.base_url}/sitemap.xml"), self.base_url
            )
        except (aiohttp.ClientError, TimeoutError, ElementTree.ParseError) as exc:
            logger.warning("Wiki %s could not be read: %r", self.base_url, exc)
            self._due = _clock() + RETRY_SECONDS
            return
        limit = asyncio.Semaphore(_PARALLEL)

        async def read(url: str) -> Page | None:
            async with limit:
                try:
                    text = page_text(await self._get(session, url))
                except (aiohttp.ClientError, TimeoutError) as exc:
                    logger.warning("Wiki page %s could not be read: %r", url, exc)
                    return None
            return Page(url, text)

        results = await asyncio.gather(*(read(url) for url in urls))
        pages: dict[str, Page] = {}
        size = 0
        for url, page in zip(urls, results, strict=True):
            page = page or self._pages.get(url)
            if page is None or not page.text:
                continue
            size += len(page.text)
            if size > MAX_CHARS:
                logger.warning(
                    "Wiki %s is too long; pages from %s on are left out",
                    self.base_url,
                    url,
                )
                break
            pages[url] = page
        complete = bool(urls) and all(results)
        if pages:
            self._pages = pages
        self._due = _clock() + (REFRESH_SECONDS if complete else RETRY_SECONDS)

    @staticmethod
    async def _get(session: aiohttp.ClientSession, url: str) -> str:
        async with session.get(url, timeout=_TIMEOUT) as response:
            response.raise_for_status()
            return await response.text(errors="replace")
