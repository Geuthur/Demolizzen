# Standard Library
from unittest.mock import AsyncMock, MagicMock

# Discord
import discord

# Django
from django.test import SimpleTestCase

# Demolizzen
from demolizzen.core.bot import MISSING_PERMISSIONS, Demolizzen
from demolizzen.tests.helpers import make_ctx, make_guild, make_interaction


def missing_access():
    response = MagicMock(status=403, reason="Forbidden")
    return discord.Forbidden(response, {"code": 50001, "message": "Missing Access"})


class InteractionErrorTest(SimpleTestCase):
    """A failed button, select or modal is answered by the bot. Missing
    permissions are told to the user instead of ending up as a traceback."""

    def setUp(self):
        self.bot = Demolizzen()
        self.bot.logger = MagicMock()
        self.interaction = make_interaction(make_guild())
        self.interaction.response.is_done = MagicMock(return_value=False)
        self.interaction.followup = MagicMock()
        self.interaction.followup.send = AsyncMock()

    async def test_missing_access_in_a_view_is_told_to_the_user(self):
        await self.bot.on_view_error(missing_access(), MagicMock(), self.interaction)

        self.interaction.response.send_message.assert_awaited_once_with(
            content=MISSING_PERMISSIONS, ephemeral=True
        )
        self.bot.logger.warning.assert_called_once()
        self.assertIn("50001", self.bot.logger.warning.call_args.args[0])
        self.bot.logger.error.assert_not_called()

    async def test_missing_access_after_an_answer_goes_to_the_followup(self):
        self.interaction.response.is_done.return_value = True

        await self.bot.on_view_error(missing_access(), MagicMock(), self.interaction)

        self.interaction.followup.send.assert_awaited_once_with(
            content=MISSING_PERMISSIONS, ephemeral=True
        )
        self.interaction.response.send_message.assert_not_awaited()

    async def test_missing_access_in_a_modal_is_told_to_the_user(self):
        await self.bot.on_modal_error(missing_access(), self.interaction)

        self.interaction.response.send_message.assert_awaited_once_with(
            content=MISSING_PERMISSIONS, ephemeral=True
        )

    async def test_other_errors_are_logged_and_answered(self):
        await self.bot.on_view_error(ValueError("boom"), MagicMock(), self.interaction)

        self.bot.logger.error.assert_called_once()
        self.assertIn("boom", self.bot.logger.error.call_args.args[0])
        self.interaction.response.send_message.assert_awaited_once_with(
            content="Something Went Wrong, Please try again Later.", ephemeral=True
        )

    async def test_a_failing_answer_is_not_raised(self):
        self.interaction.response.send_message.side_effect = missing_access()

        await self.bot.on_view_error(missing_access(), MagicMock(), self.interaction)

    async def test_missing_access_in_a_command_is_told_to_the_user(self):
        ctx = make_ctx(make_guild())
        ctx.interaction.is_expired = MagicMock(return_value=False)
        ctx.interaction.response.is_done = MagicMock(return_value=False)
        error = discord.ApplicationCommandInvokeError(missing_access())

        await self.bot.on_application_command_error(ctx, error)

        self.bot.logger.error.assert_not_called()

        ctx.respond.assert_awaited_once_with(
            content=MISSING_PERMISSIONS, ephemeral=True
        )
