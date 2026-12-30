"""Home Assistant: the states of chosen entities for page 800, and the token Home Assistant
uses to put a newsflash on every screen (``POST /api/flash``).

The address, the long-lived access token and the entity list are kept in ``settings.json`` in
the data folder, never in the code. The token stays on the server: pages only get the states.
States are read from HA's REST API (``GET /api/states``) every 30 seconds.
"""

import asyncio
import logging
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from stevefax import settings

log = logging.getLogger(__name__)

EVERY_S = 30
MAX_ENTITIES = 40
ENTITY = re.compile(r"^[a-z_]+\.[a-z0-9_]+$")


@dataclass
class State:
    entity: str
    name: str
    state: str
    unit: str = ""


class Home:
    def __init__(self, data: Path) -> None:
        self.file = data / "settings.json"
        s = self._read()
        ha = s.get("ha") or {}
        self.url: str = ha.get("url", "")
        self.token: str = ha.get("token", "")
        self.entities: list[str] = ha.get("entities") or []
        self.flash_token: str = s.get("flash_token") or ""
        if not self.flash_token:
            self.flash_token = secrets.token_urlsafe(24)
            self._save()
        self.states: list[State] = []
        self.error = ""
        self.fetched = ""
        self.enabled = True  # the page's switch on /settings: off stops the polling too

    def _read(self) -> dict[str, Any]:
        return settings.read(self.file)

    def _save(self) -> None:
        settings.update(
            self.file,
            ha={"url": self.url, "token": self.token, "entities": self.entities},
            flash_token=self.flash_token,
        )

    @property
    def on(self) -> bool:
        """Set up and switched on."""
        return bool(self.url and self.token and self.entities) and self.enabled

    def configure(self, url: str, token: str, entities: list[str]) -> str | None:
        """Keep the settings; an empty token keeps the one already saved. An error, or None."""
        url = url.strip().rstrip("/")
        u = urlsplit(url)
        if url and (u.scheme not in ("http", "https") or not u.netloc):
            return "The Home Assistant address starts with http:// or https://, such as http://192.168.1.10:8123."
        ents = [e.strip().lower() for e in entities if e.strip()]
        if bad := [e for e in ents if not ENTITY.match(e)]:
            return f"{bad[0]} isn't an entity id: use the form sensor.living_room_temperature."
        if len(ents) > MAX_ENTITIES:
            return f"You can add up to {MAX_ENTITIES} entities."
        if url and self.token and not token.strip() and url != self.url:
            return "The Home Assistant address changed: enter the token again."  # never send it somewhere new
        self.url, self.entities = url, ents
        self.token = token.strip() or self.token
        if not url:
            self.token, self.states = "", []  # turning it off forgets the token
        self._save()
        return None

    async def refresh(self, client: httpx.AsyncClient) -> None:
        if not self.on:
            return
        try:
            r = await client.get(f"{self.url}/api/states", headers={"Authorization": f"Bearer {self.token}"})
            r.raise_for_status()
            by = {s["entity_id"]: s for s in r.json()}
        except httpx.HTTPStatusError as e:
            code = e.response.status_code
            self.error = "Home Assistant refused the token (401)" if code == 401 else f"HTTP {code}"
            log.warning("home assistant: %s", self.error)
            return
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
            self.error = type(e).__name__
            log.warning("home assistant: %s", self.error)
            return
        self.states = [state(e, by.get(e)) for e in self.entities]
        self.error, self.fetched = "", datetime.now(UTC).isoformat()

    async def loop(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        async with httpx.AsyncClient(timeout=10, transport=transport) as client:
            while True:
                try:
                    await self.refresh(client)
                except Exception:
                    log.exception("home assistant refresh failed")
                await asyncio.sleep(EVERY_S)

    def settings(self) -> dict[str, Any]:
        return {"url": self.url, "token_set": bool(self.token), "entities": self.entities}


def state(entity: str, s: dict[str, Any] | None) -> State:
    if s is None:
        return State(entity, entity, "not found")
    attrs = s.get("attributes") or {}
    return State(entity, str(attrs.get("friendly_name") or entity), str(s.get("state", "")),
                 str(attrs.get("unit_of_measurement") or ""))  # fmt: skip


def value(st: State) -> tuple[str, str]:
    """The state as shown, and its colour: green for on, red when HA has no value."""
    v = st.state
    if v in ("unavailable", "unknown", "not found", ""):
        return ("Unavailable" if v != "not found" else "Not found"), "r"
    try:
        n = float(v)
        v = f"{round(n, 1):g}"
    except ValueError:
        v = v.replace("_", " ").capitalize()
    v = f"{v} {st.unit}".strip()
    return v, "g" if st.state in ("on", "open", "home", "playing", "unlocked") else "y"
