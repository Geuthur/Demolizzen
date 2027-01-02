# Standard Library
import os

# Third Party
# Secure Configs for Github
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")

TESTMODE = os.getenv("TESTMODE")

BOT_TOKEN = os.getenv("BOT_TOKEN")
SECRET_KEY = os.getenv("SECRET_KEY")

DATABASE_HOST = os.getenv("DATABASE_HOST")
DATABASE_PORT = os.getenv("DATABASE_PORT")
DATABASE_USER = os.getenv("DATABASE_USER")
DATABASE_PASSWORD = os.getenv("DATABASE_PASSWORD")
DATABASE_NAME = os.getenv("DATABASE_NAME")
# Encryption of the database connection: REQUIRED, VERIFY_CA or VERIFY_IDENTITY,
# and the certificate authority file the server's certificate is checked against.
DATABASE_SSL_MODE = os.getenv("DATABASE_SSL_MODE")
DATABASE_SSL_CA = os.getenv("DATABASE_SSL_CA")


ESI_USER_CONTACT_EMAIL = os.getenv("ESI_USER_CONTACT_EMAIL")

# Web panel: the Discord application members sign in with, and where the panel is reached.
DISCORD_CLIENT_ID = os.getenv("DISCORD_CLIENT_ID")
DISCORD_CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET")
WEB_BASE_URL = os.getenv("WEB_BASE_URL")
WEB_ALLOWED_HOSTS = os.getenv("WEB_ALLOWED_HOSTS")
WEB_DEBUG = os.getenv("WEB_DEBUG")

# Questions about Voices of War (module "vow"): answered by Claude from the
# corporation's public wiki. Without a key the bot does not answer questions.
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
VOW_QUESTIONS_MODEL = os.getenv("VOW_QUESTIONS_MODEL") or "claude-haiku-5-5"
VOW_QUESTIONS_PER_DAY = os.getenv("VOW_QUESTIONS_PER_DAY")
# Where questions are answered on the corporation's server: ids of channels or posts.
VOW_SUPPORT_CHANNEL = os.getenv("VOW_SUPPORT_CHANNEL")
VOW_WELCOME_CHANNEL = os.getenv("VOW_WELCOME_CHANNEL")
# Fuel stocks from the Auth; without the key the bot does not know them.
VOW_AUTH_URL = os.getenv("VOW_AUTH_URL")
VOW_AUTH_KEY = os.getenv("VOW_AUTH_KEY")

SETTINGS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SETTINGS_DIR)
# DATA_DIR = os.path.join(ROOT_DIR, 'data')

LOGS_DIR = "demolizzen/logs"

# Permissions
MODERATOR_ROLE_NAME = "Moderator"

# https://discordapi.com/permissions.html
BOT_PERMISSIONS = 405807557744

# Shorter cooldowns for test accounts: guild id -> member id -> seconds.
_TEST_ACCOUNTS = (784546720935182357, 240850566002114561)
COOLDOWN_OVERRIDES = {
    518052275076464640: dict.fromkeys(_TEST_ACCOUNTS, 10),
    337275567487320064: dict.fromkeys(_TEST_ACCOUNTS, 10),
}

# load extensions on start/restart
PRELOAD_EXTENSIONS = [
    "core",  # Core Module - Must be loaded first
    "owner",  # Owner Module
    "admin",  # Administration Module
    "guild",  # Guild Management Module
    "panel",  # Server Panel - per guild module switch
    "general",  # General Module
    "commands",  # Standard Commands
    "levelsystem",  # Level System Module
    "banksystem",  # Economy System
    "economy",  # Get the time in eve and around the world
    "shop",  # Shop System Module
    "games",  # Games Module
    "eveonline",  # EVE-Online Module
    "killmail",  # Killmail posting Module
    "ticket",  # Ticket System Module
    # "geuthur",                                 # Geuthur Module
    # "automod",                                 # Automod Module
    # "token",                                   # Must be activated if Modules are enabled in this section
    # "vow"                                      # Voices of War Module
]

# ESI API - Here you need to setup your Application
TOKENS = {"client_id": CLIENT_ID, "secret": CLIENT_SECRET}

# Level System

LOADER_TYPE = "message"
# If XP Chance is enabled or disabled (true = enabled, false = disabled)
XP_CHANCE = True
# Chance to earn XP when a user sends a message (Chance Rate, 1 to x) - If number = x, user gains xp
XP_CHANCE_RATE = 2
# XP Type  'words' = User xp increases by how many words were said,
#          'ranrange' = User xp increases by a random number between the min and max
#          'normal' = User xp increases by set value
XP_TYPE = "ranrange"
# The amount of xp a user gets when they send a message -- This is only used if the xp_type is set to 'normal'
XP_NORMAL_AMOUNT = 10
# The minimum amount of xp a user can gain -- This is only used if the xp_type is set to 'ranrange'
XP_RANRANGE_MIN = 1
# The maximum amount of xp a user can gain -- This is only used if the xp_type is set to 'ranrange'
XP_RANRANGE_MAX = 10
# How much XP is required per level (e.g - xp_per_level: 10 = Level 1 would require 10 xp to level up. Level 2 would require 20 xp to level up)
XP_PER_LEVEL = 100

# The default background for each user when they get added to the database || Please do not leave this as nothing!! If you get errors, it means the url is invalid.
# I recommend using imgur to get the link for your background.
DEFAULT_BACKGROUND = (
    "https://hrz.geuthur.de/static/images/discord/standardbackground.png"
)
# Default XP Colour for each user when they get added to the database
DEFAULT_XP_COLOUR = "#ffffff"
# Default Border
DEFAULT_BORDER = "https://hrz.geuthur.de/static/images/discord/standardborder.png"

# ======================================================================================
#                                   RANK
# ======================================================================================

# Sends a ping to the user that levelled up
LEVEL_UP_PING = True

# The background image for the level up card
LEVEL_UP_BACKGROUND = "https://hrz.geuthur.de/static/images/discord/Background.png"
LEVEL_UP_BACKGROUND_SHADE = "https://hrz.geuthur.de/static/images/discord/Leftshade.png"

# The amount of blur on the background image for the level up card
LEVEL_UP_BLUR = 0

# Rank Name color
NAME_COLOUR = True

# ======================================================================================
#                                   EMBED
# ======================================================================================

DISCORD_EMBED_COLOR_INFO = 0x5BC0DE
DISCORD_EMBED_COLOR_SUCCESS = 0x5CB85C
DISCORD_EMBED_COLOR_WARNING = 0xF0AD4E
DISCORD_EMBED_COLOR_DANGER = 0xD9534F
