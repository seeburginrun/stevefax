"""On This Day, page 478: what happened on today's date, from Wikipedia.

Wikipedia's own daily list leans on wars and disasters. stevefax may be up on a screen in the kitchen,
so it leaves out anything that mentions one.
"""

import logging
import random
import re
from datetime import date
from typing import Any

import httpx

from stevefax.feeds import clean

log = logging.getLogger(__name__)

URL = "https://en.wikipedia.org/api/rest_v1/feed/onthisday/{kind}/{day:%m/%d}"
MOST = 10
MAX_BYTES = 10 * 1024 * 1024
GRIM = re.compile(
    r"kill|murder|massacre|assassin|execut|bomb|attack|terror|suicid|genocid|hijack|hostage|shoot|shot|gunm|stab|rape"
    r"|abus|dead|death|died|dies|crash|sank|sink|wreck|collaps|explo|earthquake|tsunami|flood|hurricane|cyclone|famine"
    r"|epidemic|plague|disaster|injur|wounded|casualt|\bwars?\b|battle|invad|invasion|siege|troops|soldier|army|armies"
    r"|coup|riot|nazi|holocaust|lynch|slave|tortur|hanged|behead|kidnap|abduct|convict|crimes?\b|fired on|burn",
    re.I,
)


class History:
    def __init__(self) -> None:
        self.day: date | None = None  # what the events are for
        self.events: list[tuple[int, str]] = []  # year, what; oldest first
        self.error = ""

    async def _list(self, client: httpx.AsyncClient, kind: str, day: date) -> list[tuple[int, str]]:
        body = b""
        async with client.stream("GET", URL.format(kind=kind, day=day)) as r:
            r.raise_for_status()
            async for chunk in r.aiter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    raise ValueError("larger than 10 MB")
        return parse(httpx.Response(200, content=body).json()[kind])

    async def refresh(self, client: httpx.AsyncClient, today: date | None = None) -> None:
        today = today or date.today()
        if self.day == today:
            return
        try:
            found = await self._list(client, "selected", today)
            if len(found) < MOST:  # top up from the long list
                more = [e for e in await self._list(client, "events", today) if e not in found]
                found += random.Random(today.toordinal()).sample(more, min(len(more), MOST - len(found)))  # noqa: S311
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
            self.error = f"HTTP {e.response.status_code}" if isinstance(e, httpx.HTTPStatusError) else type(e).__name__
            log.warning("on this day: %s", self.error)
            return
        self.day, self.events, self.error = today, sorted(found[:MOST]), ""


def parse(items: list[dict[str, Any]]) -> list[tuple[int, str]]:
    out = []
    for e in items:
        text = re.sub(r"\s*\([^()]*pictured[^()]*\)", "", clean(str(e.get("text", ""))))
        if text and isinstance(e.get("year"), int) and not GRIM.search(text):
            out.append((e["year"], text))
    return out
