"""Asks the Auth for the corporation's fuel, on behalf of one member."""

# Standard Library
import json
import logging
from datetime import UTC, datetime

# Third Party
import aiohttp

logger = logging.getLogger(__name__)

DEFAULT_URL = "https://auth.voices-of-war.de"
PATH = "/voicesofwar/bot/fuel/"
_TIMEOUT = aiohttp.ClientTimeout(total=20)

UNAVAILABLE = "Ich erreiche die Auth gerade nicht. Versuch es später noch einmal."


class NoFuel(Exception):
    """The member gets no data; the text says why and is meant for them."""


class AuthFuel:
    """The fuel interface of aa-voicesofwar.

    The Auth decides who may know: it looks up the user who linked the Discord
    account and checks the permission ``voicesofwar.fuel_access``.
    """

    def __init__(self, url: str, key: str):
        self.url = url.rstrip("/")
        self._key = key
        self._refusals = {
            "not_linked": (
                "Dein Discord-Konto ist nicht mit der Auth verknüpft. Hol das hier "
                f"nach: <{self.url}/services/>"
            ),
            "no_permission": (
                "Auskünfte zum Treibstoff gibt es nur mit dem passenden Recht in der "
                "Auth. Wende dich an das Team, wenn du es brauchst."
            ),
        }

    async def report(self, session: aiohttp.ClientSession, discord_id: int) -> str:
        """The data for Claude. Raises :class:`NoFuel` when there is none."""
        try:
            # No redirects: the Auth answers with its login page when the
            # interface is not switched on there, and the key must not follow.
            async with session.get(
                self.url + PATH,
                params={"discord_id": str(discord_id)},
                headers={"Authorization": f"Bearer {self._key}"},
                timeout=_TIMEOUT,
                allow_redirects=False,
            ) as response:
                status = response.status
                data = await response.json() if status in (200, 403) else None
        except (aiohttp.ClientError, TimeoutError, ValueError) as exc:
            # Only the kind of error: its text can hold the request with the key.
            logger.warning(
                "The Auth could not be asked for fuel: %s", type(exc).__name__
            )
            raise NoFuel(UNAVAILABLE) from None
        if status == 200 and isinstance(data, dict):
            now = datetime.now(UTC).isoformat(timespec="minutes")
            return f"Jetzt: {now}\n{json.dumps(data, ensure_ascii=False)}"
        code = data.get("error") if isinstance(data, dict) else None
        if code in self._refusals:
            raise NoFuel(self._refusals[code])
        logger.error(
            "The Auth gave no fuel data (HTTP %s). 302 or 404: aa-voicesofwar is too "
            "old or not in APPS_WITH_PUBLIC_VIEWS. 401: VOW_AUTH_KEY differs from "
            "VOW_BOT_API_KEY. 503: Corptools is missing.",
            status,
        )
        raise NoFuel(UNAVAILABLE)
