"""The diary, page 475: the next week from calendars that have an iCal (``.ics``) address.

A private calendar's address is as good as its password, so stevefax treats it as one: it stays in
``settings.json`` on the server, and the settings page, errors and log never show it.
"""

import logging
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from stevefax import ical, settings
from stevefax.feeds import clean

log = logging.getLogger(__name__)

MAX_CALENDARS = 5
MAX_BYTES = 10 * 1024 * 1024
DAYS = 7
EVERY_S = 900
Event = tuple[datetime, datetime, bool, str]  # start, end, all day?, what


class Diary:
    def __init__(self, data: Path) -> None:
        self.file = data / "settings.json"
        self.urls: list[str] = (settings.read(self.file).get("diary") or {}).get("urls") or []
        self.found: dict[str, list[Event]] = {}  # address -> its events; kept when a later read fails
        self.error = ""
        self.fetched = 0.0
        self.enabled = True  # the page's switch on /settings: off stops the reading too

    @property
    def on(self) -> bool:
        return bool(self.urls) and self.enabled

    def configure(self, urls: list[str]) -> str | None:
        """Keep the addresses; none turns the diary off. An error, or None."""
        wanted = [u.strip().replace("webcal://", "https://", 1) for u in urls if u.strip()]
        if len(wanted) > MAX_CALENDARS:
            return f"You can add up to {MAX_CALENDARS} calendars."
        if any(not u.startswith(("http://", "https://")) for u in wanted):
            return "Each calendar address starts with https://, http:// or webcal://."
        self.urls, self.found, self.error, self.fetched = wanted, {}, "", 0.0
        settings.update(self.file, diary={"urls": self.urls})
        return None

    async def refresh(self, client: httpx.AsyncClient, force: bool = False) -> None:
        if not self.on or (not force and time.time() - self.fetched < EVERY_S):
            return
        now = datetime.now().astimezone()
        errors = []
        for i, url in enumerate(self.urls):
            try:
                body = b""
                async with client.stream("GET", url, follow_redirects=True) as r:
                    r.raise_for_status()
                    async for chunk in r.aiter_bytes():
                        body += chunk
                        if len(body) > MAX_BYTES:
                            raise ValueError("too big")
                # a week more than the page shows, in case the calendar stops answering
                until = now + timedelta(days=2 * DAYS + 1)
                self.found[url] = ical.between(body.decode("utf-8", "replace"), now - timedelta(days=1), until)
            except httpx.HTTPStatusError as e:  # never str(e): it holds the address
                errors.append(f"calendar {i + 1}: HTTP {e.response.status_code}")
            except (httpx.HTTPError, httpx.InvalidURL) as e:
                errors.append(f"calendar {i + 1}: {type(e).__name__}")
            except (ValueError, KeyError, TypeError, IndexError, OverflowError):
                errors.append(f"calendar {i + 1}: not a calendar stevefax can read")
        self.error = ", ".join(errors)
        if errors:
            log.warning("diary: %s", self.error)
        else:
            self.fetched = time.time()

    def days(self, now: datetime | None = None) -> list[tuple[datetime, list[Event]]]:
        """Each of the next 7 days that has something on it. An event over several days is on each."""
        now = now or datetime.now().astimezone()
        events = sorted((e for found in self.found.values() for e in found), key=lambda e: (e[0], not e[2], e[3]))
        out = []
        for n in range(DAYS):
            day = datetime(now.year, now.month, now.day) + timedelta(days=n)
            start, end = day.astimezone(), (day + timedelta(days=1)).astimezone()
            on = [e for e in events if e[0] < end and (e[1] > start or e[0] >= start)]
            on = [e for e in on if n or e[2] or e[1] > now or e[0] >= now]  # today's finished events go
            if on:
                out.append((start, on))
        return out

    @staticmethod
    def line(event: Event, day: datetime) -> tuple[str, str]:
        """When and what, for one day of the event."""
        start, _, all_day, what = event
        at: Any = "All day" if all_day else f"{start:%H:%M}" if start >= day else "Still on"
        return at, clean(what) or "Something"
