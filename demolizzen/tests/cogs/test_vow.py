# Standard Library
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

# Django
from django.test import SimpleTestCase

# Demolizzen
from demolizzen.cogs.vow._questions import DEFAULT_WELCOME_CHANNEL, WELCOME_START
from demolizzen.cogs.vow.vow import TICKET_BUTTON_ID, Vow


class VowSetupTest(SimpleTestCase):
    def test_loads_before_the_event_loop_runs(self):
        # py-cord views need a running loop; extensions load before there is one.
        bot = MagicMock()

        Vow(bot)

        bot.add_view.assert_not_called()

    async def test_ready_registers_the_ticket_button_once(self):
        bot = MagicMock()
        cog = Vow(bot)
        bot.add_view.reset_mock()
        cog._view_registered = False

        await cog.on_ready()
        await cog.on_ready()

        (view,) = (call.args[0] for call in bot.add_view.call_args_list)
        self.assertTrue(view.is_persistent())
        self.assertEqual([item.custom_id for item in view.children], [TICKET_BUTTON_ID])

    async def test_loaded_while_running_registers_the_button_immediately(self):
        bot = MagicMock()

        Vow(bot)

        bot.add_view.assert_called_once()


class VowWelcomeTest(SimpleTestCase):
    async def greet(self, assistant):
        cog = Vow(MagicMock(user=SimpleNamespace(id=1, mention="<@1>")))
        cog.questions.assistant = assistant
        cog.questions.welcome_channel = DEFAULT_WELCOME_CHANNEL
        channel = MagicMock(send=AsyncMock())
        member = MagicMock(mention="<@7>")
        member.guild.id = cog.access
        member.guild.get_channel.return_value = channel
        await cog.on_member_join(member)
        member.guild.get_channel.assert_called_once_with(DEFAULT_WELCOME_CHANNEL)
        return channel.send.await_args.args[0]

    async def test_greeting_says_that_the_bot_can_be_asked(self):
        text = await self.greet(MagicMock())
        self.assertTrue(text.startswith(WELCOME_START))
        self.assertIn("<@1>", text)
        self.assertLess(len(text), 2000)

    async def test_greeting_does_not_promise_answers_without_a_key(self):
        self.assertNotIn("<@1>", await self.greet(None))


class VowTicketButtonTest(SimpleTestCase):
    async def click(self, ticket_cog):
        interaction = MagicMock()
        interaction.client.get_cog = MagicMock(return_value=ticket_cog)
        interaction.response.send_message = AsyncMock()
        view = Vow.PersistentTicketView(MagicMock())
        await view.children[0].callback(interaction)
        return interaction

    async def test_button_opens_a_ticket_through_the_ticket_module(self):
        ticket_cog = MagicMock()
        ticket_cog.actions.start_open = AsyncMock()

        interaction = await self.click(ticket_cog)

        interaction.client.get_cog.assert_called_once_with("TicketSystem")
        ticket_cog.actions.start_open.assert_awaited_once_with(interaction)
        interaction.response.send_message.assert_not_awaited()

    async def test_button_says_so_when_tickets_are_not_loaded(self):
        interaction = await self.click(None)

        interaction.response.send_message.assert_awaited_once()
        self.assertTrue(
            interaction.response.send_message.await_args.kwargs["ephemeral"]
        )
