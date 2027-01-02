# Standard Library
from unittest.mock import AsyncMock, patch

# Third Party
import aiohttp

# Django
from django.test import SimpleTestCase

# Demolizzen
from demolizzen.services import wiki
from demolizzen.services.wiki import Page, Wiki, page_text, page_urls

BASE = "https://wiki.example.com"


def sitemap(*urls):
    locs = "".join(f"<url><loc>{url}</loc></url>" for url in urls)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{locs}</urlset>'
    )


def page(text):
    return (
        "<html><body><nav>Menu</nav>"
        f'<div id="wiki-prerender"><header>Top</header><main>{text}</main></div>'
        "<footer>End</footer></body></html>"
    )


class PageTextTest(SimpleTestCase):
    def test_only_the_content_is_read_block_by_block(self):
        html = page(
            "<h1>Steuer</h1><p>100 <b>Millionen</b> &amp; mehr</p>"
            "<script>x()</script><ul><li>eins</li><li>zwei<br/>drei</li></ul>"
        )
        self.assertEqual(
            page_text(html), "Steuer\n100 Millionen & mehr\neins\nzwei\ndrei"
        )

    def test_page_without_prerendered_text_is_empty(self):
        self.assertEqual(page_text("<main>Login</main>"), "")


class PageUrlsTest(SimpleTestCase):
    def test_sorted_and_only_from_the_wiki(self):
        xml = sitemap(
            f"{BASE}/b",
            f"{BASE}/a",
            "https://evil.example/x",
            "http://wiki.example.com/c",
        )
        self.assertEqual(page_urls(xml, BASE), [f"{BASE}/a", f"{BASE}/b"])


class WikiTest(SimpleTestCase):
    def setUp(self):
        self.now = 1000.0
        self.enterContext(patch.object(wiki, "_clock", lambda: self.now))
        self.wiki = Wiki(BASE)
        self.site = {
            f"{BASE}/sitemap.xml": sitemap(f"{BASE}/b", f"{BASE}/a"),
            f"{BASE}/a": page("A1"),
            f"{BASE}/b": page("B1"),
        }
        self.get = AsyncMock(side_effect=self.fetch)
        self.enterContext(patch.object(Wiki, "_get", self.get))

    async def fetch(self, _session, url):
        value = self.site[url]
        if isinstance(value, Exception):
            raise value
        return value

    async def test_pages_are_kept_for_an_hour(self):
        first = await self.wiki.pages(None)
        self.site[f"{BASE}/a"] = page("A2")
        self.now += wiki.REFRESH_SECONDS - 1
        self.assertEqual(await self.wiki.pages(None), first)
        self.assertEqual(first, [Page(f"{BASE}/a", "A1"), Page(f"{BASE}/b", "B1")])
        self.now += 1
        self.assertEqual((await self.wiki.pages(None))[0].text, "A2")

    async def test_unreadable_page_keeps_its_last_text_and_is_tried_again_soon(self):
        await self.wiki.pages(None)
        self.now += wiki.REFRESH_SECONDS
        self.site[f"{BASE}/a"] = aiohttp.ClientError("down")
        self.site[f"{BASE}/b"] = page("B2")
        self.assertEqual([p.text for p in await self.wiki.pages(None)], ["A1", "B2"])
        self.site[f"{BASE}/a"] = page("A2")
        self.now += wiki.RETRY_SECONDS
        self.assertEqual([p.text for p in await self.wiki.pages(None)], ["A2", "B2"])

    async def test_wiki_down_keeps_all_pages(self):
        before = await self.wiki.pages(None)
        self.now += wiki.REFRESH_SECONDS
        self.site[f"{BASE}/sitemap.xml"] = TimeoutError()
        self.assertEqual(await self.wiki.pages(None), before)

    async def test_wiki_down_from_the_start_gives_nothing(self):
        self.site[f"{BASE}/sitemap.xml"] = "<html>not xml"
        self.assertEqual(await self.wiki.pages(None), [])

    async def test_deleted_page_disappears(self):
        await self.wiki.pages(None)
        self.now += wiki.REFRESH_SECONDS
        self.site[f"{BASE}/sitemap.xml"] = sitemap(f"{BASE}/b")
        self.assertEqual([p.text for p in await self.wiki.pages(None)], ["B1"])

    async def test_empty_page_is_left_out_and_not_read_again_early(self):
        self.site[f"{BASE}/a"] = page("")
        self.assertEqual([p.text for p in await self.wiki.pages(None)], ["B1"])
        reads = self.get.await_count
        self.now += wiki.RETRY_SECONDS
        await self.wiki.pages(None)
        self.assertEqual(self.get.await_count, reads)

    async def test_size_is_limited(self):
        with patch.object(wiki, "MAX_CHARS", 3):
            self.assertEqual([p.text for p in await self.wiki.pages(None)], ["A1"])
