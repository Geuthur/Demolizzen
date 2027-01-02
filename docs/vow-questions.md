# Questions about Voices of War

The module `vow` answers questions with Claude. Its sources:

- the public wiki <https://wiki.voices-of-war.de>, read live,
- the website and the apps of the Auth, as text files in `demolizzen/cogs/vow/knowledge/`. Each file
  starts with the address that is named as source. Change them when the website or an app changes, and
  keep them public knowledge: this repository is public.

## How members ask

- On the Voices of War server: mention the bot or its role of the same name, or reply to one of
  its answers. It answers in two places only: the post "Support Bot" (`VOW_SUPPORT_CHANNEL`) and the
  welcome channel (`VOW_WELCOME_CHANNEL`). Anywhere else a mention only gets a pointer to the post.
- On the test server: everywhere.
- By direct message, if they are a member of the Voices of War server (or of the test server in `GUILD_IDS`). Messages of anyone else are
  ignored, as before.

Questions about the corporation are answered from these sources only, with the page named. If
they say nothing about it, the bot says so; if they disagree, the wiki counts. Apart from fuel
(below) the bot has no access to data inside the Auth, and it gives no information about members. General EVE questions may also be answered from Claude's own
knowledge, and the answer says so.

## Welcome channel

People outside the corporation read along there. The bot helps with applying, signing in and everything
that is in the public wiki or on the website. It never reads fuel data there, whoever asks. The message
for new members says that they can ask the bot, and what it does not tell them.

## Fuel of the corporation

"Where are helium fuel blocks?" or "Which structure runs out first?" is answered with data from the
Corporation Audit, which the bot reads through aa-voicesofwar.

- Only members whose Discord account is linked in the Auth and who have the permission
  `voicesofwar.fuel_access` there get an answer. The Auth checks this on every question.
- The answer always comes by direct message. In the channel the bot only says that it was sent.
- The bot can read fuel only: no other assets, wallets or members.

To switch it on, set `VOW_BOT_API_KEY` and `APPS_WITH_PUBLIC_VIEWS` in the `local.py` of the Auth (see
the changelog of aa-voicesofwar), enter the same key as `VOW_AUTH_KEY` in `.env` and restart both.

## Setup

1. Load the module: `EXTRA_EXTENSIONS=vow` in `.env`.
1. Create a key on <https://platform.claude.com> and set a monthly spend limit there. The API is
   billed by use, separately from a Claude subscription.
1. Enter the key as `ANTHROPIC_API_KEY` in `.env`, install the new dependency (`pip install -e .`) and
   restart the bot. Without a key the bot does not answer questions.

`VOW_QUESTIONS_MODEL` changes the model (default `claude-haiku-5-5`). The model has to support
`effort`; Haiku 4.5 and Sonnet 4.5 do not.

## Limits

- 10 questions per member and hour.
- 200 questions per day all together, `VOW_QUESTIONS_PER_DAY` changes that. Both counts start again
  when the bot restarts.
- The bot reads the wiki again when its copy is older than an hour. It reads only text: instructions
  that exist only as a picture are unknown to it.

## What leaves the server

The question, the recent messages of that conversation and the source texts go to Anthropic's API. Names
and IDs of members are not added. For a question about fuel the fuel data of the corporation goes there
too. The Auth receives the Discord ID of the member who asks.
