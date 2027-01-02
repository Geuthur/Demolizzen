# Standard Library
import json

# Third Party
import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer

# Django
from django.test import SimpleTestCase

# Demolizzen
from demolizzen.cogs.vow import _fuel
from demolizzen.cogs.vow._fuel import PATH, UNAVAILABLE, AuthFuel, NoFuel


class AuthFuelTest(SimpleTestCase):
    """Asks a real local server, so that the request is a real one."""

    async def ask(
        self, status=200, body='{"corporations": []}', headers=None, kind="json"
    ):
        self.requests = []

        async def respond(request):
            self.requests.append(request)
            return web.Response(
                status=status,
                text=body,
                content_type=f"application/{kind}",
                headers=headers,
            )

        app = web.Application()
        app.router.add_get(PATH, respond)
        app.router.add_get("/login", respond)
        async with TestServer(app) as server, aiohttp.ClientSession() as session:
            return await AuthFuel(f"{server.make_url('')}", "test-key").report(
                session, 7
            )

    async def test_sends_key_and_member_and_returns_the_data(self):
        text = await self.ask(body='{"corporations": ["Ärger"]}')
        (request,) = self.requests
        self.assertEqual(request.headers["Authorization"], "Bearer test-key")
        self.assertEqual(dict(request.query), {"discord_id": "7"})
        first, _, data = text.partition("\n")
        self.assertTrue(first.startswith("Jetzt: 20"))
        self.assertEqual(json.loads(data), {"corporations": ["Ärger"]})

    async def test_refusals_are_explained(self):
        for code, word in (("not_linked", "verknüpft"), ("no_permission", "Recht")):
            with self.subTest(code=code), self.assertRaisesRegex(NoFuel, word):
                await self.ask(403, json.dumps({"error": code}))

    async def test_wrong_setup_is_logged_and_a_login_page_not_followed(self):
        for status in (302, 401, 403, 404, 503):
            with (
                self.subTest(status=status),
                self.assertLogs(_fuel.logger, "ERROR"),
                self.assertRaisesRegex(NoFuel, UNAVAILABLE),
            ):
                await self.ask(status, "{}", {"Location": "/login"})
            self.assertEqual(len(self.requests), 1)

    async def test_key_stays_out_of_the_log(self):
        for status in (200, 403):
            with (
                self.subTest(status=status),
                self.assertLogs(_fuel.logger, "WARNING") as log,
                self.assertRaises(NoFuel) as raised,
            ):
                await self.ask(status, "<html>", kind="xhtml+xml")
            self.assertNotIn("test-key", "".join(log.output))
            self.assertIsNone(raised.exception.__cause__)

    async def test_no_json_and_no_server(self):
        with self.assertLogs(_fuel.logger, "WARNING"), self.assertRaises(NoFuel):
            await self.ask(body="<html>")
        async with aiohttp.ClientSession() as session:
            with self.assertLogs(_fuel.logger, "WARNING"), self.assertRaises(NoFuel):
                await AuthFuel("http://127.0.0.1:1", "k").report(session, 7)
