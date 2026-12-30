"""Plex for page 850: what's playing now, each with its poster in block graphics. Jellyfin
(``jellyfin.py``) reuses this class with its own API calls.

The server address and token are kept in ``settings.json`` in the data folder, never in the
code; the token stays on the server. Sessions are read from ``/status/sessions`` every 15
seconds; each poster is fetched once, small, through Plex's own image resizer.
"""

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
from PIL import Image

from stevefax import settings
from stevefax.mosaic import picture

log = logging.getLogger(__name__)

EVERY_S = 15
POSTER = (14, 14)  # cells: 28 x 42 pixels
KEEP_POSTERS = 20


@dataclass
class Playing:
    title: str
    subtitle: str = ""  # the show, or the artist
    detail: str = ""  # S02 E05, the year, or the album
    user: str = ""
    device: str = ""
    state: str = ""  # playing, paused, buffering
    offset: int = 0  # ms
    duration: int = 0  # ms
    thumb: str = ""
    key: str = ""  # the session and what it's playing: a new key is a new start
    kind: str = ""


def announcement(p: Playing) -> str:
    """'Sam is watching Bluey S02 E05: Sleepytime'."""
    verb = "listening to" if p.kind == "track" else "watching"
    what = p.title
    if p.kind == "episode":
        what = f"{p.subtitle} {p.detail}: {p.title}".replace("  ", " ")
    elif p.kind == "track" and p.subtitle:
        what = f"{p.title} by {p.subtitle}"
    return f"{p.user or 'Someone'} is {verb} {what}"


def parse(m: dict[str, Any]) -> Playing:
    kind = m.get("type")
    p = Playing(str(m.get("title", "")), thumb=str(m.get("thumb", "")), kind=str(kind or ""))
    p.key = f"{m.get('sessionKey', '')}:{m.get('ratingKey', '')}"
    if kind == "episode":
        p.subtitle = str(m.get("grandparentTitle", ""))
        s, e = m.get("parentIndex"), m.get("index")
        p.detail = f"S{int(s):02} E{int(e):02}" if s is not None and e is not None else ""
        p.thumb = str(m.get("grandparentThumb") or p.thumb)
    elif kind == "track":
        p.subtitle, p.detail = str(m.get("grandparentTitle", "")), str(m.get("parentTitle", ""))
        p.thumb = str(m.get("parentThumb") or p.thumb)
    elif m.get("year"):
        p.detail = str(m["year"])
    player = m.get("Player") or {}
    p.user = str((m.get("User") or {}).get("title", ""))
    p.device = str(player.get("title") or player.get("product") or "")
    p.state = str(player.get("state", ""))
    p.offset, p.duration = int(m.get("viewOffset") or 0), int(m.get("duration") or 0)
    return p


class Plex:
    KEY, LABEL, EXAMPLE = "plex", "Plex", "https://192-168-1-20.<id>.plex.direct:32400"

    def __init__(self, data: Path) -> None:
        self.file = data / "settings.json"
        p = self._read().get(self.KEY) or {}
        self.url: str = p.get("url", "")
        self.token: str = p.get("token", "")
        self.announce: bool = p.get("announce", True)
        self.on_start: Callable[[str, str], None] | None = None
        self.seen: set[str] | None = None  # None until the first look, so nothing already on is announced
        self.playing: list[Playing] = []
        self.posters: dict[str, list[list[dict[str, str]]]] = {}
        self.enabled = True  # the page's switch on /settings: off stops the polling too
        self.error = ""

    def _read(self) -> dict[str, Any]:
        return settings.read(self.file)

    @property
    def on(self) -> bool:
        """Set up and switched on."""
        return bool(self.url and self.token) and self.enabled

    def configure(self, url: str, token: str, announce: bool = True) -> str | None:
        """Keep the settings; an empty token keeps the one already saved. An error, or None."""
        url = url.strip().rstrip("/")
        u = urlsplit(url)
        if url and (u.scheme not in ("http", "https") or not u.netloc):
            return f"The {self.LABEL} address starts with http:// or https://, such as {self.EXAMPLE}."
        if url and self.token and not token.strip() and url != self.url:
            return f"The {self.LABEL} address changed: enter the token again."  # never send it somewhere new
        self.url, self.announce = url, announce
        self.token = token.strip() or self.token
        if not url:
            self.token, self.playing = "", []  # turning it off forgets the token
        settings.update(self.file, **{self.KEY: {"url": self.url, "token": self.token, "announce": self.announce}})
        return None

    def headers(self) -> dict[str, str]:
        return {"X-Plex-Token": self.token, "Accept": "application/json"}

    async def sessions(self, client: httpx.AsyncClient) -> list[Playing]:
        r = await client.get(f"{self.url}/status/sessions", headers=self.headers())
        r.raise_for_status()
        return [parse(m) for m in r.json()["MediaContainer"].get("Metadata") or []]

    def poster_request(self, thumb: str) -> tuple[str, dict[str, Any]]:
        """The address and query for a small poster, through Plex's own image resizer."""
        return f"{self.url}/photo/:/transcode", {"url": thumb, "width": 112, "height": 168, "minSize": 1, "upscale": 1}

    async def refresh(self, client: httpx.AsyncClient) -> None:
        if not self.on:
            return
        try:
            playing = await self.sessions(client)
        except httpx.HTTPStatusError as e:
            code = e.response.status_code
            self.error = f"{self.LABEL} refused the token (401)" if code == 401 else f"HTTP {code}"
            log.warning("%s: %s", self.KEY, self.error)
            return
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as e:
            self.error = type(e).__name__
            if self.KEY == "plex" and ("CERTIFICATE" in str(e) or isinstance(e, httpx.RemoteProtocolError)):
                # Plex set to require secure connections: its certificate only covers *.plex.direct
                self.error += ". Use Plex's plex.direct address, such as https://192-168-1-20.<id>.plex.direct:32400"
            log.warning("%s: %s", self.KEY, self.error)
            return
        for p in playing:
            if p.thumb and p.thumb not in self.posters:
                if art := await self.poster(client, p.thumb):
                    self.posters[p.thumb] = art
        keep = {p.thumb for p in playing}
        while len(self.posters) > KEEP_POSTERS and (old := next((k for k in self.posters if k not in keep), None)):
            del self.posters[old]
        keys = {p.key for p in playing}
        if self.seen is not None and self.announce and self.on_start:
            for p in playing:
                if p.key not in self.seen and p.state != "paused":
                    self.on_start("Now playing", announcement(p))
        self.seen = keys
        self.playing, self.error = playing, ""

    async def poster(self, client: httpx.AsyncClient, thumb: str) -> list[list[dict[str, str]]]:
        """The poster as block graphics, or [] when the server can't give it."""
        url, params = self.poster_request(thumb)
        try:
            r = await client.get(url, params=params, headers=self.headers())
            r.raise_for_status()
            with Image.open(BytesIO(r.content)) as img:
                return picture(img, *POSTER)
        except (httpx.HTTPError, OSError, ValueError) as e:
            log.warning("%s poster: %s", self.KEY, type(e).__name__)
            return []

    async def loop(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        async with httpx.AsyncClient(timeout=10, transport=transport) as client:
            while True:
                try:
                    await self.refresh(client)
                except Exception:
                    log.exception("%s refresh failed", self.KEY)
                await asyncio.sleep(EVERY_S)
