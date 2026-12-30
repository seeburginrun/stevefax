"""The feed list (``feeds.json``) and the stories fetched from each feed (``cache.json``).

Each feed owns a block of pages: its index at ``page`` and one page per story after it, up to
``STORIES`` stories or the next feed's page, whichever comes first.
"""

import asyncio
import html
import json
import logging
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import feedparser
import httpx

from stevefax import settings

log = logging.getLogger(__name__)

RESERVED = {400: 400, 470: 480, 600: 629, 700: 700, 800: 800, 850: 850}  # see pages.py
# the pages /settings can turn off
SWITCHES = ("weather", "stars", "games", "recipes", "broadband", "adblock", "diary", "jokes", "server",
            "history", "charts", "tv", "quiz", "home", "now")  # fmt: skip
STORIES = 29  # pages after the feed's index page: 101 is the index, 102-130 the stories
MAX_BYTES = 3 * 1024 * 1024
REFRESH_S = 300
DEFAULT_FEEDS = [
    {"name": "News", "url": "https://feeds.bbci.co.uk/news/rss.xml", "page": 101},
    {"name": "World", "url": "https://feeds.bbci.co.uk/news/world/rss.xml", "page": 140},
    {"name": "Sport", "url": "https://feeds.bbci.co.uk/sport/rss.xml", "page": 301},
    {"name": "Technology", "url": "https://feeds.bbci.co.uk/news/technology/rss.xml", "page": 501},
]


@dataclass
class Story:
    title: str
    summary: str
    link: str = ""
    published: str = ""  # ISO time, or empty


@dataclass
class Feed:
    name: str
    url: str
    page: int
    stories: list[Story] = field(default_factory=list)
    fetched: str = ""  # ISO time of the last good fetch
    error: str = ""

    def moved(self, to: "Feed") -> "Feed":
        """This feed's stories under another name and page."""
        return Feed(to.name, to.url, to.page, self.stories, self.fetched, self.error)


def clean(text: str) -> str:
    """Plain text from a feed's HTML: tags dropped, entities decoded, spaces squeezed."""
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text).replace(" ", " ")
    text = text.translate(str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", "…": "..."}))
    return re.sub(r"\s+", " ", text).strip()


def parse(body: bytes) -> list[Story]:
    d = feedparser.parse(body)
    out = []
    for e in d.entries:
        title = clean(e.get("title", ""))
        if not title:
            continue
        when = e.get("published_parsed") or e.get("updated_parsed")
        published = datetime(*when[:6], tzinfo=UTC).isoformat() if when else ""
        link = e.get("link", "")
        if not link.startswith(("https://", "http://")):
            link = ""  # a feed could send javascript: links, and the screen puts this on "Full story"
        out.append(Story(title, clean(e.get("summary", "")), link, published))
    return out[:STORIES]


def validate(name: str, url: str, page: int, others: list[Feed]) -> str | None:
    """An error message, or None when the feed can be added."""
    if not name.strip() or len(name.strip()) > 20:
        return "Give it a name of up to 20 characters."
    if not re.match(r"^https?://[^\s/]+", url.strip()):
        return "The address must start with http:// or https://."
    if not 101 <= page <= 899:
        return "Pick a page from 101 to 899 (100 is the index)."
    for first, last in RESERVED.items():
        if page <= last and first <= page + STORIES:
            names = {400: "the weather", 470: "horoscopes, games, the diary, pop charts and other built-in pages",
                     600: "the TV listings",
                     700: "the quiz",
                     800: "Home Assistant"}  # fmt: skip
            what = names.get(first, "Plex")
            return f"Pages {first}-{last} are {what}: pick a page below {first - STORIES} or above {last}."
    for f in others:
        if abs(f.page - page) <= STORIES:
            return f"Page {page} is too close to {f.name} on {f.page}: leave {STORIES + 1} pages between feeds."
    return None


class Feeds:
    """The feeds, their cached stories, and the loop that refreshes them."""

    def __init__(self, data: Path, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.data = data
        data.mkdir(parents=True, exist_ok=True)
        self.transport = transport
        self.feeds: list[Feed] = self._load()
        from stevefax.weather import Weather

        self.weather = Weather(data)
        from stevefax.tv import Listings

        self.tv = Listings(data)
        from stevefax.quiz import Quiz

        self.quiz = Quiz(data)
        from stevefax.ha import Home

        self.home = Home(data)
        from stevefax.plex import Plex

        self.plex = Plex(data)
        from stevefax.jellyfin import Jellyfin

        self.jellyfin = Jellyfin(data)
        from stevefax.screens import Screens

        self.screens = Screens(data)
        from stevefax.brand import Brand

        self.brand = Brand(data)
        from stevefax.charts import Charts

        self.charts = Charts(data)
        from stevefax.adblock import AdBlock
        from stevefax.diary import Diary
        from stevefax.history import History
        from stevefax.mealie import Mealie
        from stevefax.server import Server
        from stevefax.speedtest import Speedtest

        self.mealie, self.speedtest, self.adblock = Mealie(data), Speedtest(data), AdBlock(data)
        self.diary, self.server, self.history = Diary(data), Server(data), History()
        flash = settings.read(data / "flash.json")  # kept so a restart doesn't drop a flash still showing
        self.flash: dict[str, Any] = flash if flash.get("until", 0) > time.time() else {}  # id, title, text, until
        self.switches: dict[str, bool] = {}
        self.set_switches(settings.read(data / "settings.json").get("pages") or {}, save=False)
        self.plex.on_start = self.jellyfin.on_start = lambda title, text: self.set_flash(title, text, 20)

    def page_on(self, name: str) -> bool:
        """Whether a page's switch on /settings is on (every page starts on)."""
        return self.switches.get(name, True)

    def set_switches(self, switches: dict[str, bool], save: bool = True) -> None:
        """Turn pages on or off. An integration that's off stops fetching, too."""
        self.switches = {name: bool(switches.get(name, True)) for name in SWITCHES}
        self.home.enabled = self.page_on("home")
        self.plex.enabled = self.jellyfin.enabled = self.page_on("now")
        self.charts.enabled = self.page_on("charts")
        self.mealie.enabled = self.page_on("recipes")
        self.speedtest.enabled = self.page_on("broadband")
        self.adblock.enabled = self.page_on("adblock")
        self.diary.enabled = self.page_on("diary")
        self.server.enabled = self.page_on("server")
        if save:
            settings.update(self.data / "settings.json", pages=self.switches)

    def set_flash(self, title: str, text: str, seconds: int) -> None:
        """Show a newsflash on every screen for ``seconds``; an empty text clears it."""
        self.flash.clear()
        if text:
            self.flash.update(id=uuid.uuid4().hex, title=title, text=text, until=time.time() + seconds)
        settings.write_json(self.data / "flash.json", self.flash)

    # ------------------------------------------------------------ files

    def _load(self) -> list[Feed]:
        conf = self.data / "feeds.json"
        raw = json.loads(conf.read_text(encoding="utf-8")) if conf.exists() else DEFAULT_FEEDS
        cache: dict[str, Any] = {}
        if (self.data / "cache.json").exists():
            try:
                cache = json.loads((self.data / "cache.json").read_text(encoding="utf-8"))
            except ValueError:
                cache = {}
        feeds = []
        for f in raw:
            c = cache.get(f["url"], {})
            feeds.append(
                Feed(
                    f["name"],
                    f["url"],
                    int(f["page"]),
                    [Story(**s) for s in c.get("stories", [])],
                    c.get("fetched", ""),
                )
            )
        return sorted(feeds, key=lambda f: f.page)

    def _write(self, name: str, data: Any) -> None:
        settings.write_json(self.data / name, data, indent=1)

    def save(self) -> None:
        self.feeds.sort(key=lambda f: f.page)
        self._write("feeds.json", [{"name": f.name, "url": f.url, "page": f.page} for f in self.feeds])

    def save_cache(self) -> None:
        self._write(
            "cache.json", {f.url: {"stories": [asdict(s) for s in f.stories], "fetched": f.fetched} for f in self.feeds}
        )

    # ------------------------------------------------------------ changes

    def add(self, name: str, url: str, page: int) -> str | None:
        if err := validate(name, url, page, self.feeds):
            return err
        self.feeds.append(Feed(name.strip(), url.strip(), page))
        self.save()
        return None

    def remove(self, page: int) -> None:
        self.feeds = [f for f in self.feeds if f.page != page]
        self.save()
        self.save_cache()

    # ------------------------------------------------------------ fetching

    async def fetch(self, client: httpx.AsyncClient, feed: Feed) -> None:
        try:
            async with client.stream("GET", feed.url) as r:
                r.raise_for_status()
                body = b""
                async for chunk in r.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise ValueError("feed is larger than 3 MB")
            stories = parse(body)
            if not stories:
                raise ValueError("no stories in the feed")
            feed.stories, feed.error = stories, ""
            feed.fetched = datetime.now(UTC).isoformat()
        except (httpx.HTTPError, ValueError) as e:
            feed.error = f"{type(e).__name__}: {e}"[:200]
            log.warning("feed %s: %s", feed.name, feed.error)

    async def refresh(self) -> None:
        async with httpx.AsyncClient(
            timeout=15,
            follow_redirects=True,
            transport=self.transport,
            headers={"User-Agent": "stevefax/0.17 (RSS reader)"},
        ) as client:
            jobs = [self.fetch(client, f) for f in list(self.feeds)]
            jobs += [self.weather.refresh(client)] if self.page_on("weather") else []
            jobs += [self.tv.refresh(client)] if self.page_on("tv") else []
            jobs += [self.quiz.refresh(client)] if self.page_on("quiz") else []
            jobs += [self.history.refresh(client)] if self.page_on("history") else []
            # these do nothing unless set up and switched on
            jobs += [x.refresh(client) for x in (self.charts, self.mealie, self.speedtest, self.adblock, self.diary,
                                               self.server)]  # fmt: skip
            await asyncio.gather(*jobs)
        self.save_cache()

    async def loop(self) -> None:
        while True:
            try:
                await self.refresh()
            except Exception:
                log.exception("refresh failed")
            await asyncio.sleep(REFRESH_S)
