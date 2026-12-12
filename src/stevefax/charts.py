"""Your own pop charts for page 480: the week's most-played songs and artists, from your
scrobbles on Last.fm or Libre.fm.

Both answer the same API (``user.gettoptracks`` and ``user.gettopartists``). Last.fm needs a
free API key; Libre.fm takes any. The service, username and key are kept in ``settings.json``
in the data folder; the key stays on the server. The charts are read once an hour.
"""

import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from stevefax import settings

log = logging.getLogger(__name__)

SERVICES = {
    "lastfm": ("Last.fm", "https://ws.audioscrobbler.com/2.0/"),
    "librefm": ("Libre.fm", "https://libre.fm/2.0/"),
}
EVERY_S = 3600
TOP = 10
USER = re.compile(r"^[A-Za-z0-9_.-]{2,40}$")
KEY = re.compile(r"^[0-9a-f]{32}$")
ANY_KEY = "0" * 32  # Libre.fm doesn't check the key


@dataclass
class Entry:
    name: str
    artist: str = ""  # tracks only
    plays: int = 0


class Charts:
    def __init__(self, data: Path) -> None:
        self.file = data / "settings.json"
        c = settings.read(self.file).get("charts") or {}
        self.service: str = c.get("service", "lastfm")
        self.user: str = c.get("user", "")
        self.key: str = c.get("key", "")
        self.tracks: list[Entry] = []
        self.artists: list[Entry] = []
        self.error = ""
        self.fetched = 0.0  # time.time() of the last good read
        self.enabled = True  # the page's switch on /settings: off stops the reading too

    @property
    def label(self) -> str:
        return SERVICES[self.service][0]

    @property
    def on(self) -> bool:
        """Set up and switched on."""
        return bool(self.user and (self.key or self.service == "librefm")) and self.enabled

    def configure(self, service: str, user: str, key: str) -> str | None:
        """Keep the settings; an empty key keeps the one already saved. An error, or None."""
        if service not in SERVICES:
            return "Pick Last.fm or Libre.fm."
        user, key = user.strip(), key.strip().lower()
        if user and not USER.match(user):
            return "That isn't a Last.fm or Libre.fm username: use letters, numbers, dots, hyphens or underscores."
        if key and not KEY.match(key):
            return "A Last.fm API key is 32 letters and numbers, from last.fm/api/account/create."
        self.service, self.user = service, user
        self.key = key or self.key
        if service == "lastfm" and user and not self.key:
            return "Last.fm needs an API key: make a free one at last.fm/api/account/create."
        if not user:
            self.key, self.tracks, self.artists = "", [], []  # turning it off forgets the key
        self.fetched = 0.0
        settings.update(self.file, charts={"service": self.service, "user": self.user, "key": self.key})
        return None

    async def _top(self, client: httpx.AsyncClient, method: str) -> list[dict[str, Any]]:
        params = {"method": method, "user": self.user, "period": "7day", "limit": TOP, "format": "json",
                  "api_key": self.key if self.service == "lastfm" else ANY_KEY}  # fmt: skip
        r = await client.get(SERVICES[self.service][1], params=params)
        body = r.json()
        if isinstance(body, dict) and "error" in body:
            raise ValueError(str(body.get("message") or body["error"]))
        r.raise_for_status()
        key = method.removeprefix("user.get")  # toptracks, topartists
        items = body[key][key.removeprefix("top")[:-1]]  # track, artist
        return items if isinstance(items, list) else [items]  # one item comes back bare

    async def refresh(self, client: httpx.AsyncClient, force: bool = False) -> None:
        if not self.on or (not force and time.time() - self.fetched < EVERY_S):
            return
        try:
            tracks = await self._top(client, "user.gettoptracks")
            artists = await self._top(client, "user.gettopartists")
            self.tracks = [Entry(str(t["name"]), str((t.get("artist") or {}).get("name", "")),
                                 int(t.get("playcount") or 0)) for t in tracks][:TOP]  # fmt: skip
            self.artists = [Entry(str(a["name"]), plays=int(a.get("playcount") or 0)) for a in artists][:TOP]
        except httpx.HTTPStatusError as e:
            self.error = f"HTTP {e.response.status_code}"  # not str(e): its address holds the API key
            log.warning("charts: %s", self.error)
            return
        except httpx.HTTPError as e:
            self.error = type(e).__name__
            log.warning("charts: %s", self.error)
            return
        except (ValueError, KeyError, TypeError) as e:
            self.error = f"{type(e).__name__}: {e}"[:200]
            log.warning("charts: %s", self.error)
            return
        self.error, self.fetched = "", time.time()
