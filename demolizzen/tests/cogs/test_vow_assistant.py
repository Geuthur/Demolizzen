# Standard Library
import json

# Third Party
import anthropic
import httpx2

# Django
from django.test import SimpleTestCase

# Demolizzen
from demolizzen.cogs.vow._assistant import (
    Assistant,
    NoAnswer,
    system_prompt,
    user_prompt,
)
from demolizzen.services.wiki import Page

PAGES = [Page("https://wiki.example.com/a", "100 Millionen ISK")]


class PromptTest(SimpleTestCase):
    def test_pages_are_in_the_prompt_with_their_address(self):
        prompt = system_prompt(PAGES)
        self.assertIn('adresse="https://wiki.example.com/a"', prompt)
        self.assertIn("100 Millionen ISK", prompt)
        self.assertEqual(prompt, system_prompt(PAGES))

    def test_history_comes_before_the_question(self):
        self.assertEqual(user_prompt("Und wann?"), "Und wann?")
        text = user_prompt("Und wann?", [(False, "Steuer?"), (True, "100 Mio")])
        self.assertIn("Mitglied: Steuer?\nDemolizzen: 100 Mio", text)
        self.assertTrue(text.endswith("Neue Frage: Und wann?"))


class AssistantTest(SimpleTestCase):
    """Runs the real SDK against a fake server, so the request is a real one."""

    def assistant(self, status=200, content=None, stop_reason="end_turn"):
        self.requests = []

        def respond(request):
            self.requests.append(json.loads(request.content))
            if status != 200:
                return httpx2.Response(
                    status,
                    json={"type": "error", "error": {"type": "x", "message": "no"}},
                )
            return httpx2.Response(
                200,
                json={
                    "id": "msg_1",
                    "type": "message",
                    "role": "assistant",
                    "model": "claude-haiku-5-5",
                    "content": content or [],
                    "stop_reason": stop_reason,
                    "stop_sequence": None,
                    "usage": {"input_tokens": 1, "output_tokens": 1},
                },
            )

        assistant = Assistant("test-key", "claude-haiku-5-5")
        assistant._client = anthropic.AsyncAnthropic(
            api_key="test-key",
            max_retries=0,
            http_client=anthropic.DefaultAsyncHttpxClient(
                transport=httpx2.MockTransport(respond)
            ),
        )
        return assistant

    async def test_answer_is_the_text_and_the_wiki_is_cached(self):
        assistant = self.assistant(
            content=[
                {"type": "thinking", "thinking": "", "signature": "s"},
                {"type": "text", "text": " 100 Mio "},
            ]
        )
        self.assertEqual(await assistant.answer("Steuer?", PAGES), "100 Mio")
        (body,) = self.requests
        self.assertEqual(body["model"], "claude-haiku-5-5")
        self.assertEqual(body["system"][0]["cache_control"], {"type": "ephemeral"})
        self.assertNotIn("Steuer?", body["system"][0]["text"])
        self.assertEqual(body["messages"], [{"role": "user", "content": "Steuer?"}])

    async def test_refusal_and_empty_answer_are_no_answer(self):
        text = [{"type": "text", "text": "Teil"}]
        for content, reason in ((text, "refusal"), ([], "end_turn")):
            with self.subTest(reason=reason), self.assertRaises(NoAnswer):
                with self.assertLogs("demolizzen.cogs.vow._assistant", "WARNING"):
                    await self.assistant(content=content, stop_reason=reason).answer(
                        "?", PAGES
                    )

    async def test_api_error_is_logged_and_no_answer(self):
        with self.assertLogs("demolizzen.cogs.vow._assistant", "ERROR"):
            with self.assertRaises(NoAnswer):
                await self.assistant(status=401).answer("?", PAGES)
