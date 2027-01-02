"""Answers members of Voices of War who mention the bot or write to it."""

# Standard Library
import logging
import time
from collections import deque
from datetime import timedelta
from pathlib import Path

# Discord
import discord

# Demolizzen
from demolizzen import config
from demolizzen.cogs.vow._assistant import Answer, Assistant, NoAnswer
from demolizzen.cogs.vow._fuel import DEFAULT_URL, AuthFuel, NoFuel
from demolizzen.services.wiki import Page, Wiki

logger = logging.getLogger(__name__)

# Voices of War and the server the module is tested on.
VOW_GUILD_ID = 476405195585355776
GUILD_IDS = (VOW_GUILD_ID, 518052275076464640)
# The post "Support Bot", where members ask.
DEFAULT_SUPPORT_CHANNEL = 1588916033106743316
# New people are greeted here, so everyone on the server can read it.
DEFAULT_WELCOME_CHANNEL = 714908793351176319
WIKI_URL = "https://wiki.voices-of-war.de"

USER_LIMIT = 10
USER_WINDOW = 3600
DAY = 86400
DEFAULT_PER_DAY = 200
MAX_QUESTION = 1500
MESSAGE_LIMIT = 2000
# A direct message is a conversation as long as nobody pauses longer than this.
HISTORY_MESSAGES = 6
HISTORY_AGE = timedelta(minutes=30)

# How the greeting of a new member starts, see ``vow.py``.
WELCOME_START = "**__Willkommen, "

GREETING = (
    "Frag mich etwas zu Voices of War oder EVE Online, zum Beispiel: "
    "„Wie hoch ist die Corpsteuer?“"
)
TOO_LONG = f"Die Frage ist zu lang, bitte höchstens {MAX_QUESTION} Zeichen."
USER_LIMIT_REACHED = (
    f"Du hast {USER_LIMIT} Fragen in der letzten Stunde gestellt. "
    "Versuch es später noch einmal."
)
DAY_LIMIT_REACHED = (
    "Für heute sind alle Fragen aufgebraucht. Versuch es morgen noch einmal "
    f"oder schau ins Wiki: <{WIKI_URL}>"
)
FAILED = (
    "Ich kann gerade nicht antworten. Versuch es später noch einmal "
    f"oder schau ins Wiki: <{WIKI_URL}>"
)

ELSEWHERE = (
    "Fragen beantworte ich nur im Beitrag {support}, im Willkommensbereich oder "
    "per Direktnachricht. Stell sie mir bitte dort."
)
SENT_PRIVATELY = "Die Antwort habe ich dir als Direktnachricht geschickt."
PRIVATE_CLOSED = (
    "Diese Antwort darf ich dir nur als Direktnachricht schicken, du nimmst aber "
    "keine von mir an. Erlaube Direktnachrichten von Mitgliedern dieses Servers und "
    "frag noch einmal."
)

KNOWLEDGE_DIR = Path(__file__).parent / "knowledge"

_clock = time.monotonic


def own_pages() -> list[Page]:
    """What the wiki does not say: the website and the apps of the Auth.

    The website is drawn by JavaScript and the Auth needs a login, so their
    public parts are kept as files: the address in the first line, then the text.
    """
    pages = []
    for file in sorted(KNOWLEDGE_DIR.glob("*.md")):
        url, _, text = file.read_text(encoding="utf-8").partition("\n")
        pages.append(Page(url.strip(), text.strip()))
    return pages


def per_day(value: str | None) -> int:
    """The daily limit from the setting, or the default if it is no number."""
    try:
        return max(0, int(value)) if value and value.strip() else DEFAULT_PER_DAY
    except ValueError:
        logger.error("VOW_QUESTIONS_PER_DAY is not a number: %r", value)
        return DEFAULT_PER_DAY


def channel_id(value: str | None, default: int) -> int:
    """The channel, post or thread from the setting, or the default."""
    try:
        return int(value) if value and value.strip() else default
    except ValueError:
        logger.error("Not the id of a channel: %r", value)
        return default


def split(text: str) -> list[str]:
    """Cut an answer into messages Discord accepts, at line ends if possible."""
    parts = []
    while len(text) > MESSAGE_LIMIT:
        cut = text.rfind("\n", 1, MESSAGE_LIMIT)
        if cut <= 0:
            cut = MESSAGE_LIMIT
        parts.append(text[:cut])
        text = text[cut:].lstrip("\n")
    if text.strip():
        parts.append(text)
    return parts


class Limits:
    """Counts questions: per member and hour, and all together per day."""

    def __init__(self, day_limit: int):
        self.day_limit = day_limit
        self._all: deque[float] = deque()
        self._users: dict[int, deque[float]] = {}

    def refusal(self, user_id: int) -> str | None:
        """Why the member may not ask now; ``None`` counts the question."""
        now = _clock()
        while self._all and self._all[0] <= now - DAY:
            self._all.popleft()
        for known in list(self._users):
            times = self._users[known]
            while times and times[0] <= now - USER_WINDOW:
                times.popleft()
            if not times:
                del self._users[known]
        times = self._users.get(user_id, deque())
        if len(times) >= USER_LIMIT:
            return USER_LIMIT_REACHED
        if len(self._all) >= self.day_limit:
            return DAY_LIMIT_REACHED
        times.append(now)
        self._users[user_id] = times
        self._all.append(now)
        return None


class Questions:
    """Decides which messages are questions and answers them."""

    def __init__(self, bot):
        self.bot = bot
        self.wiki = Wiki(WIKI_URL)
        self.own_pages = own_pages()
        self.limits = Limits(per_day(config.VOW_QUESTIONS_PER_DAY))
        self.support_channel = channel_id(
            config.VOW_SUPPORT_CHANNEL, DEFAULT_SUPPORT_CHANNEL
        )
        self.welcome_channel = channel_id(
            config.VOW_WELCOME_CHANNEL, DEFAULT_WELCOME_CHANNEL
        )
        self.assistant = (
            Assistant(config.ANTHROPIC_API_KEY, config.VOW_QUESTIONS_MODEL)
            if config.ANTHROPIC_API_KEY
            else None
        )
        self.fuel = (
            AuthFuel(config.VOW_AUTH_URL or DEFAULT_URL, config.VOW_AUTH_KEY)
            if config.VOW_AUTH_KEY
            else None
        )
        if self.assistant is None:
            logger.info("ANTHROPIC_API_KEY is not set: questions are not answered.")
        else:
            logger.info("Questions are answered by %s.", self.assistant.model)

    def is_asked(self, message: discord.Message) -> bool:
        """Whether the message is meant for the bot and comes from the right people.

        On the servers of :data:`GUILD_IDS` the bot has to be mentioned, or it
        gets a reply to one of its answers. Where it does not answer questions
        a reply is not enough: it posts other things there, like killmails. A
        direct message is answered only for members of one of these servers: the
        bot is on many others, and every answer costs money.
        """
        if self.assistant is None or self.bot.user is None or message.author.bot:
            return False
        if message.type not in (
            discord.MessageType.default,
            discord.MessageType.reply,
        ):
            return False
        if message.guild is not None:
            return message.guild.id in GUILD_IDS and (
                self.mentioned(message)
                or (self.answers_in(message) and self.replied(message) is not None)
            )
        return any(
            guild is not None and guild.get_member(message.author.id) is not None
            for guild in map(self.bot.get_guild, GUILD_IDS)
        )

    def mentioned(self, message: discord.Message) -> bool:
        """Whether the text mentions the bot or its own role of the same name.

        ``mentions`` alone is not enough, a reply with the ping on is in it too.
        """
        return (
            self.bot.user in message.mentions
            and any(text in message.content for text in self._own_mentions())
        ) or message.guild.self_role in message.role_mentions

    def _own_mentions(self) -> list[str]:
        return [f"<@{self.bot.user.id}>", f"<@!{self.bot.user.id}>"]

    def replied(self, message: discord.Message) -> discord.Message | None:
        """The answer of the bot this one replies to, also with the ping off.

        The greeting of a new member is no answer: people reply to it to
        introduce themselves.
        """
        replied = message.reference.resolved if message.reference else None
        if (
            isinstance(replied, discord.Message)
            and replied.author == self.bot.user
            and not replied.content.startswith(WELCOME_START)
        ):
            return replied
        return None

    def is_welcome(self, message: discord.Message) -> bool:
        """Whether it was written where new people are greeted, threads included."""
        return message.guild is not None and self.welcome_channel in (
            message.channel.id,
            getattr(message.channel, "parent_id", None),
        )

    def answers_in(self, message: discord.Message) -> bool:
        """Whether questions are answered there; on the test server everywhere."""
        return (
            message.guild is None
            or message.guild.id != VOW_GUILD_ID
            or message.channel.id == self.support_channel
            or self.is_welcome(message)
        )

    def elsewhere(self) -> str:
        """Where to ask instead."""
        return ELSEWHERE.format(support=f"<#{self.support_channel}>")

    def question(self, message: discord.Message) -> str:
        """What was asked, without the mention of the bot."""
        text = message.content
        mentions = self._own_mentions()
        if message.guild is not None and message.guild.self_role is not None:
            mentions.append(message.guild.self_role.mention)
        for mention in mentions:
            text = text.replace(mention, " ")
        return text.strip()

    async def history(self, message: discord.Message) -> list[tuple[bool, str]]:
        """What was said before: the answered message, or the recent direct messages."""
        if message.guild is None:
            try:
                before = await message.channel.history(
                    limit=HISTORY_MESSAGES,
                    before=message,
                    after=message.created_at - HISTORY_AGE,
                    oldest_first=False,
                ).flatten()
            except discord.HTTPException:
                return []
            return [
                (item.author.id == self.bot.user.id, item.content)
                for item in reversed(before)
                # Too long to be answered is also too long to be sent along.
                if 0 < len(item.content) <= MESSAGE_LIMIT
                and (
                    item.author.id == self.bot.user.id
                    or len(item.content) <= MAX_QUESTION
                )
            ]
        replied = self.replied(message)
        return [(True, replied.content)] if replied and replied.content else []

    async def handle(self, message: discord.Message) -> None:
        """Answer the message if it is a question for the bot."""
        if not self.is_asked(message):
            return
        try:
            await self._answer(message)
        except discord.HTTPException as exc:
            # No right to write there, or the question was deleted meanwhile.
            logger.warning(
                "Question in channel %s could not be answered: %s",
                message.channel.id,
                exc,
            )

    async def _answer(self, message: discord.Message) -> None:
        if not self.answers_in(message):
            await self._reply(message, self.elsewhere())
            return
        question = self.question(message)
        if not question:
            await self._reply(message, GREETING)
            return
        if len(question) > MAX_QUESTION:
            await self._reply(message, TOO_LONG)
            return
        refusal = self.limits.refusal(message.author.id)
        if refusal is not None:
            await self._reply(message, refusal)
            return
        public = self.is_welcome(message)
        async with message.channel.typing():
            pages = await self.wiki.pages(self.bot.session)
            if not pages:
                await self._reply(message, FAILED)
                return
            try:
                answer = await self.assistant.answer(
                    question,
                    self.own_pages + pages,
                    await self.history(message),
                    # Everyone reads along there, so nobody gets internal data.
                    None if public else self._fuel_of(message.author.id),
                    public,
                )
            except NoFuel as exc:
                answer = Answer(str(exc))
            except NoAnswer:
                answer = Answer(FAILED)
        if answer.private and message.guild is not None:
            await self._send_privately(message, answer.text)
            return
        for part in split(answer.text):
            await self._reply(message, part)

    def _fuel_of(self, user_id: int):
        """Reads the fuel for this member, or ``None`` if the bot has no key for it."""
        if self.fuel is None:
            return None
        return lambda: self.fuel.report(self.bot.session, user_id)

    async def _send_privately(self, message: discord.Message, text: str) -> None:
        """Answer by direct message; the channel only reads that it was sent."""
        try:
            for part in split(text):
                await message.author.send(
                    part, allowed_mentions=discord.AllowedMentions.none()
                )
        except discord.Forbidden:
            await self._reply(message, PRIVATE_CLOSED)
            return
        except discord.HTTPException as exc:
            logger.warning("A direct message could not be sent: %s", exc)
            await self._reply(message, FAILED)
            return
        await self._reply(message, SENT_PRIVATELY)

    @staticmethod
    async def _reply(message: discord.Message, text: str) -> None:
        # An answer must never ping a role or everyone, whatever was asked.
        await message.reply(text, allowed_mentions=discord.AllowedMentions.none())
