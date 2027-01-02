# Standard Library
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

# Discord
import discord

# Django
from django.test import SimpleTestCase

# Demolizzen
from demolizzen.cogs.vow import _questions
from demolizzen.cogs.vow._assistant import Answer, NoAnswer
from demolizzen.cogs.vow._fuel import NoFuel
from demolizzen.cogs.vow._questions import (
    DEFAULT_WELCOME_CHANNEL,
    GUILD_IDS,
    WELCOME_START,
    Limits,
    Questions,
    channel_id,
    per_day,
    split,
)
from demolizzen.services.wiki import Page

BOT = SimpleNamespace(id=1, bot=True)
BOT_ROLE = SimpleNamespace(id=2, mention="<@&2>")
VOW, TEST_SERVER = GUILD_IDS
SUPPORT = 500
PAGES = [Page("https://wiki.example.com/a", "text")]


class QuestionsTest(SimpleTestCase):
    def setUp(self):
        self.members = {7}
        guild = MagicMock()
        guild.get_member = lambda uid: object() if uid in self.members else None
        bot = MagicMock(user=BOT)
        bot.get_guild = lambda gid: guild if gid == VOW else None
        with (
            patch.object(_questions.config, "ANTHROPIC_API_KEY", "test-key"),
            patch.object(_questions.config, "VOW_SUPPORT_CHANNEL", str(SUPPORT)),
            patch.object(_questions.config, "VOW_WELCOME_CHANNEL", None),
        ):
            self.questions = Questions(bot)
        self.questions.wiki.pages = AsyncMock(return_value=PAGES)
        self.questions.assistant = MagicMock(
            answer=AsyncMock(return_value=Answer("100 Mio"))
        )

    def message(self, content="<@1> Steuer?", guild=VOW, mentions=(BOT,), author=7):
        message = MagicMock()
        message.type = discord.MessageType.default
        message.content = content
        message.author = SimpleNamespace(id=author, bot=False)
        message.guild = (
            None if guild is None else SimpleNamespace(id=guild, self_role=BOT_ROLE)
        )
        message.channel.id = SUPPORT
        message.channel.parent_id = None
        message.role_mentions = []
        message.mentions = list(mentions)
        message.reference = None
        message.created_at = datetime(2027, 1, 2, tzinfo=UTC)
        message.reply = AsyncMock()
        message.channel.history.return_value.flatten = AsyncMock(return_value=[])
        return message

    def sent(self, message):
        return [call.args[0] for call in message.reply.await_args_list]

    async def test_mention_is_answered_without_pinging_anyone(self):
        message = self.message()
        await self.questions.handle(message)
        self.assertEqual(self.sent(message), ["100 Mio"])
        allowed = message.reply.await_args.kwargs["allowed_mentions"]
        self.assertFalse(allowed.everyone or allowed.roles or allowed.users)
        question, pages, history, fuel, public = (
            self.questions.assistant.answer.await_args.args
        )
        self.assertEqual((question, history), ("Steuer?", []))
        self.assertEqual(pages[-1], PAGES[0])
        self.assertIsNone(fuel, "no key for the Auth")
        self.assertFalse(public)

    async def test_elsewhere_a_mention_only_gets_a_pointer(self):
        message = self.message()
        message.channel.id = 600
        await self.questions.handle(message)
        (text,) = self.sent(message)
        self.assertIn(f"<#{SUPPORT}>", text)
        self.questions.assistant.answer.assert_not_awaited()
        self.questions.support_channel = None
        self.assertIn("„Support Bot“", self.questions.elsewhere())

    async def test_a_reply_elsewhere_is_left_alone(self):
        message = self.message("gg")  # the ping of the reply is in the mentions
        message.channel.id = 600
        message.reference = SimpleNamespace(
            resolved=MagicMock(spec=discord.Message, author=BOT, content="Killmail")
        )
        await self.questions.handle(message)
        message.reply.assert_not_awaited()

    async def test_the_test_server_has_no_limits(self):
        message = self.message(guild=TEST_SERVER)
        message.channel.id = 600
        await self.questions.handle(message)
        self.assertEqual(self.sent(message), ["100 Mio"])

    async def test_welcome_channel_is_public_and_never_reads_fuel(self):
        self.questions.fuel = MagicMock()
        in_thread = self.message()
        in_thread.channel.id = 601
        in_thread.channel.parent_id = DEFAULT_WELCOME_CHANNEL
        in_channel = self.message()
        in_channel.channel.id = DEFAULT_WELCOME_CHANNEL
        for message in (in_channel, in_thread):
            await self.questions.handle(message)
            self.assertEqual(self.sent(message), ["100 Mio"])
            *_, fuel, public = self.questions.assistant.answer.await_args.args
            self.assertIsNone(fuel)
            self.assertTrue(public)

    async def test_introducing_oneself_below_the_greeting_is_no_question(self):
        message = self.message("Hallo, ich bin neu")
        message.channel.id = DEFAULT_WELCOME_CHANNEL
        message.reference = SimpleNamespace(
            resolved=MagicMock(
                spec=discord.Message, author=BOT, content=f"{WELCOME_START}<@7>!__**"
            )
        )
        await self.questions.handle(message)
        message.reply.assert_not_awaited()

    async def test_the_role_of_the_bot_counts_as_mention(self):
        message = self.message("<@&2> Steuer?", mentions=())
        message.role_mentions = [BOT_ROLE]
        await self.questions.handle(message)
        self.assertEqual(self.questions.assistant.answer.await_args.args[0], "Steuer?")
        other = self.message("<@&3> Steuer?", mentions=())
        other.role_mentions = [SimpleNamespace(id=3, mention="<@&3>")]
        other.guild.self_role = None
        await self.questions.handle(other)
        other.reply.assert_not_awaited()

    async def test_who_is_ignored(self):
        bot_author = self.message()
        bot_author.author.bot = True
        joined = self.message()
        joined.type = discord.MessageType.new_member
        ignored = {
            "not mentioned": self.message(mentions=()),
            "other server": self.message(guild=99),
            "direct message of a stranger": self.message(guild=None, author=8),
            "another bot": bot_author,
            "system message": joined,
        }
        for name, message in ignored.items():
            with self.subTest(name):
                await self.questions.handle(message)
                message.reply.assert_not_awaited()
        self.questions.assistant.answer.assert_not_awaited()

    async def test_without_key_nothing_is_answered(self):
        self.questions.assistant = None
        message = self.message()
        await self.questions.handle(message)
        message.reply.assert_not_awaited()

    async def test_direct_message_of_a_member_has_its_history(self):
        message = self.message("Und wann?", guild=None, mentions=())
        message.channel.history.return_value.flatten.return_value = [
            SimpleNamespace(author=BOT, content="100 Mio"),
            SimpleNamespace(author=SimpleNamespace(id=7), content="Steuer?"),
            SimpleNamespace(
                author=SimpleNamespace(id=7),
                content="x" * (_questions.MAX_QUESTION + 1),
            ),
        ]
        await self.questions.handle(message)
        self.assertEqual(
            self.questions.assistant.answer.await_args.args[2],
            [(False, "Steuer?"), (True, "100 Mio")],
        )

    async def test_reply_to_the_bot_knows_what_it_said(self):
        message = self.message()
        replied = MagicMock(spec=discord.Message, author=BOT, content="100 Mio")
        message.reference = SimpleNamespace(resolved=replied)
        self.assertEqual(await self.questions.history(message), [(True, "100 Mio")])
        message.mentions = []
        self.assertTrue(self.questions.is_asked(message), "reply with the ping off")
        replied.author = SimpleNamespace(id=9)
        self.assertFalse(self.questions.is_asked(message))
        self.assertEqual(await self.questions.history(message), [])

    async def test_empty_and_too_long_questions_cost_nothing(self):
        for content, answer in (
            ("<@1> ", _questions.GREETING),
            ("<@1>" + "x" * (_questions.MAX_QUESTION + 1), _questions.TOO_LONG),
        ):
            message = self.message(content)
            await self.questions.handle(message)
            self.assertEqual(self.sent(message), [answer])
        self.questions.assistant.answer.assert_not_awaited()

    async def test_failures_are_told(self):
        self.questions.assistant.answer.side_effect = NoAnswer
        message = self.message()
        await self.questions.handle(message)
        self.assertEqual(self.sent(message), [_questions.FAILED])
        self.questions.wiki.pages.return_value = []
        message = self.message()
        await self.questions.handle(message)
        self.assertEqual(self.sent(message), [_questions.FAILED])

    async def test_private_answer_goes_to_the_member_only(self):
        self.questions.assistant.answer.return_value = Answer("geheim", private=True)
        message = self.message()
        message.author.send = AsyncMock()
        await self.questions.handle(message)
        self.assertEqual(message.author.send.await_args.args, ("geheim",))
        self.assertEqual(self.sent(message), [_questions.SENT_PRIVATELY])

        message = self.message(guild=None)
        await self.questions.handle(message)
        self.assertEqual(self.sent(message), ["geheim"])

    async def test_private_answer_stays_private_if_the_member_takes_no_messages(self):
        self.questions.assistant.answer.return_value = Answer("geheim", private=True)
        message = self.message()
        message.author.send = AsyncMock(
            side_effect=discord.Forbidden(
                MagicMock(status=403, reason="Forbidden"), "Cannot send messages"
            )
        )
        await self.questions.handle(message)
        self.assertEqual(self.sent(message), [_questions.PRIVATE_CLOSED])
        message = self.message()
        message.author.send = AsyncMock(
            side_effect=discord.HTTPException(
                MagicMock(status=500, reason="Error"), "down"
            )
        )
        with self.assertLogs(_questions.logger, "WARNING"):
            await self.questions.handle(message)
        self.assertEqual(self.sent(message), [_questions.FAILED])

    async def test_fuel_is_read_for_the_author(self):
        self.questions.fuel = MagicMock(report=AsyncMock(return_value="data"))
        await self.questions.handle(self.message(author=7))
        fuel = self.questions.assistant.answer.await_args.args[3]
        self.assertEqual(await fuel(), "data")
        self.questions.fuel.report.assert_awaited_once_with(
            self.questions.bot.session, 7
        )

    async def test_refused_fuel_is_explained(self):
        self.questions.assistant.answer.side_effect = NoFuel("kein Recht")
        message = self.message()
        await self.questions.handle(message)
        self.assertEqual(self.sent(message), ["kein Recht"])

    async def test_missing_rights_do_not_raise(self):
        message = self.message()
        message.reply.side_effect = discord.Forbidden(
            MagicMock(status=403, reason="Forbidden"), "Missing Permissions"
        )
        with self.assertLogs(_questions.logger, "WARNING"):
            await self.questions.handle(message)

    def test_own_pages_name_their_source(self):
        pages = self.questions.own_pages
        self.assertEqual(len(pages), 3)
        for page in pages:
            self.assertTrue(page.url.startswith("https://"), page.url)
            self.assertTrue(page.text)
        auth = pages[0].text
        for app in ("taxsystem", "bpforge", "aafenrir", "onboarding", "audit/r"):
            self.assertIn(f"https://auth.voices-of-war.de/{app}/", auth)


class LimitsTest(SimpleTestCase):
    def setUp(self):
        self.now = 0.0
        self.enterContext(patch.object(_questions, "_clock", lambda: self.now))

    def test_member_limit_ends_after_an_hour_and_is_per_member(self):
        limits = Limits(100)
        for _ in range(_questions.USER_LIMIT):
            self.assertIsNone(limits.refusal(1))
        self.assertEqual(limits.refusal(1), _questions.USER_LIMIT_REACHED)
        self.assertIsNone(limits.refusal(2))
        self.now = _questions.USER_WINDOW
        self.assertIsNone(limits.refusal(1))

    def test_day_limit_counts_everyone(self):
        limits = Limits(2)
        self.assertIsNone(limits.refusal(1))
        self.assertIsNone(limits.refusal(2))
        self.assertEqual(limits.refusal(3), _questions.DAY_LIMIT_REACHED)
        self.now = _questions.DAY
        self.assertIsNone(limits.refusal(3))

    def test_channel_setting(self):
        self.assertEqual(channel_id("12"), 12)
        self.assertIsNone(channel_id(""))
        with self.assertLogs(_questions.logger, "ERROR"):
            self.assertEqual(channel_id("#support", 5), 5)

    def test_setting(self):
        self.assertEqual(per_day("50"), 50)
        self.assertEqual(per_day("0"), 0)
        self.assertEqual(per_day(" "), _questions.DEFAULT_PER_DAY)
        with self.assertLogs(_questions.logger, "ERROR"):
            self.assertEqual(per_day("viele"), _questions.DEFAULT_PER_DAY)


class SplitTest(SimpleTestCase):
    def test_long_answers_are_cut_at_line_ends(self):
        text = "a" * 1500 + "\n" + "b" * 1500
        self.assertEqual(split(text), ["a" * 1500, "b" * 1500])
        self.assertEqual([len(p) for p in split("x" * 4500)], [2000, 2000, 500])
        self.assertEqual(split("kurz"), ["kurz"])
