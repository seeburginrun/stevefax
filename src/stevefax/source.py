"""What the recipe, broadband and ad blocking pages share: a server on your own network with an
address and a secret, read on a timer.

The address and the secret are kept in ``settings.json`` in the data folder. The secret stays on
the server: it's never in a page, an error or the log.
"""

import logging
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from stevefax import settings

log = logging.getLogger(__name__)


class Source:
    KEY = ""  # its section in settings.json
    LABEL = ""
    SECRET = "token"
    EVERY_S = 900

    def __init__(self, data: Path) -> None:
        self.file = data / "settings.json"
        self.saved: dict[str, Any] = settings.read(self.file).get(self.KEY) or {}
        self.url: str = self.saved.get("url", "")
        self.token: str = self.saved.get("token", "")
        self.error = ""
        self.fetched = 0.0  # time.time() of the last good read
        self.enabled = True  # the page's switch on /settings: off stops the reading too

    @property
    def on(self) -> bool:
        """Set up and switched on."""
        return bool(self.url and self.token) and self.enabled

    def forget(self) -> None:
        """Drop what the last read brought back."""

    def configure(self, url: str, token: str, **extra: Any) -> str | None:
        """Keep the settings; an empty token keeps the one already saved. An error, or None."""
        url, token = url.strip().rstrip("/"), token.strip()
        u = urlsplit(url)
        if url and (u.scheme not in ("http", "https") or not u.netloc or u.username is not None):
            return f"The {self.LABEL} address starts with http:// or https://, such as http://192.168.1.20:8080."
        if url and self.token and not token and url != self.url:
            return f"The {self.LABEL} address changed: enter the {self.SECRET} again."  # never send it somewhere new
        self.url = url
        self.token = (token or self.token) if url else ""  # turning it off forgets the token
        self.fetched, self.error = 0.0, ""
        self.forget()
        self.saved = {"url": self.url, "token": self.token, **extra}
        settings.update(self.file, **{self.KEY: self.saved})
        return None

    async def get(self, client: httpx.AsyncClient, path: str, **kw: Any) -> Any:
        r = await client.get(f"{self.url}{path}", follow_redirects=False, **kw)
        r.raise_for_status()
        return r.json()

    async def read(self, client: httpx.AsyncClient) -> None:
        raise NotImplementedError

    async def refresh(self, client: httpx.AsyncClient, force: bool = False) -> None:
        if not self.on or (not force and time.time() - self.fetched < self.EVERY_S):
            return
        try:
            await self.read(client)
        except httpx.HTTPStatusError as e:  # not str(e): keep addresses out of the pages and the log
            code = e.response.status_code
            self.error = f"{self.LABEL} refused the {self.SECRET} ({code})" if code in (401, 403) else f"HTTP {code}"
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, KeyError, TypeError, AttributeError) as e:
            self.error = type(e).__name__
        else:
            self.error, self.fetched = "", time.time()
            return
        log.warning("%s: %s", self.KEY, self.error)
