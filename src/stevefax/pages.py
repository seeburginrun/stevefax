"""Teletext pages built from the feeds.

A page is 24 rows of 40 characters. Row 0 (the header with the page number and clock) and row
23 (the four coloured Fastext links) are drawn by the browser; a page here is rows 1 to 22.
Each row is a list of cells ``{"t": text, "fg": colour, "bg": colour}``, and ``"dh": true``
makes it double height (it then fills two rows), and ``"go": n`` makes the row a link to
page n. ``"hide": true`` leaves a row blank until someone presses Reveal. Colours are the teletext eight:
k (black), r, g, y, b, m, c, w.
"""

import textwrap
from datetime import UTC, date, datetime, timedelta
from typing import Any

from stevefax.diary import Diary
from stevefax.feeds import Feed, Feeds, Story
from stevefax.games import issue
from stevefax.ha import value
from stevefax.jokes import today as jokes_today
from stevefax.mealie import Meal
from stevefax.mosaic import ICONS, STEVE, encode, word
from stevefax.server import KINDS, size
from stevefax.source import Source
from stevefax.stars import COLOURS, SIGNS, reading
from stevefax.weather import describe

W = 40
ROWS = 22  # rows 1-22
INDEX = 100
WEATHER = 400
STARS = 470
GAMES = 471
RECIPES = 472
BROADBAND = 473
ADBLOCK = 474
DIARY = 475
JOKES = 476
SERVER = 477
HISTORY = 478
CHARTS = 480
TV = 600
QUIZ = 700
HOME = 800
NOW = 850
TV_LAST = 629  # TV owns 600-629: the listings and a page per channel

Row = dict[str, Any]
SWITCHED = {
    WEATHER: "weather",
    STARS: "stars",
    GAMES: "games",
    RECIPES: "recipes",
    BROADBAND: "broadband",
    ADBLOCK: "adblock",
    DIARY: "diary",
    JOKES: "jokes",
    SERVER: "server",
    HISTORY: "history",
    CHARTS: "charts",
    TV: "tv",
    QUIZ: "quiz",
    HOME: "home",
    NOW: "now",
}  # page -> its switch


def text(t: str, fg: str = "w", bg: str = "k") -> Row:
    return {"cells": [{"t": t[:W].ljust(W), "fg": fg, "bg": bg}]}


def band(title: str, sub: str = "", fg: str = "y", bg: str = "b") -> Row:
    """A double-height title band, with the subpage ("1/2") at its right end."""
    left = f" {title.upper()}"[: W - len(sub) - 1]
    return {
        "dh": True,
        "cells": [{"t": left.ljust(W - len(sub) - 1), "fg": fg, "bg": bg}, {"t": f"{sub} ", "fg": "w", "bg": bg}],
    }


def entry(title: str, page: int, fg: str = "w") -> list[Row]:
    """A headline with its page number at the right, as on an index page: up to two rows, kept
    together on one subpage."""
    lines = textwrap.wrap(title, 34) or [""]
    if len(lines) > 2:
        lines = [lines[0], textwrap.shorten(" ".join(lines[1:]), 34, placeholder="...")]
    rows = [
        {
            "go": page,
            "cells": [{"t": f" {lines[0]}".ljust(36), "fg": fg, "bg": "k"}, {"t": f"{page:>3} ", "fg": "c", "bg": "k"}],
        }
    ]
    rows += [{"go": page, "cells": [{"t": f"  {line}".ljust(W), "fg": fg, "bg": "k"}]} for line in lines[1:]]
    return rows


def height(rows: list[Row]) -> int:
    return sum(2 if r.get("dh") else 1 for r in rows)


def split(title: str, head: list[Row], body: list[Row | list[Row]], top: list[Row] | None = None) -> list[list[Row]]:
    """Subpages: the band (or ``top``) and ``head`` on each, ``body`` spread over as many as
    needed. A list inside ``body`` is a group of rows that stays on one subpage."""
    per = ROWS - (height(top) if top else 3) - height(head)  # the band (2) and a blank row (1)
    chunks: list[list[Row]] = [[]]
    for item in body:
        group = item if isinstance(item, list) else [item]
        if chunks[-1] and height(chunks[-1]) + height(group) > per:
            chunks.append([])
        chunks[-1] += group
    n = len(chunks)
    return [
        [*(top or [band(title, f"{i + 1}/{n}" if n > 1 else ""), text("")]), *head, *c] for i, c in enumerate(chunks)
    ]


def logo(name: str = "stevefax", icon: list[list[dict[str, str]]] | None = None) -> list[Row]:
    """The name in block graphics on a blue band, as the services' own index pages had, with
    Steve (or the household's own icon, 6 x 3 cells) kicking in from the left."""
    art = encode(word(name))
    pics = icon or [[{"t": kick, "fg": "w", "bg": "b"}] for kick in encode(STEVE)]
    left = (W - 6 - 1 - len(art[0])) // 2
    rows = [
        {
            "cells": [
                {"t": " " * left, "fg": "w", "bg": "b"},
                *pic,
                {"t": " ", "fg": "w", "bg": "b"},
                {"t": line, "fg": "y", "bg": "b"},
                {"t": " " * (W - left - 6 - 1 - len(line)), "fg": "y", "bg": "b"},
            ]
        }
        for pic, line in zip(pics, art, strict=True)
    ]
    return [*rows, text("")]


ICON_FG = {"moon": "w", "sun": "y", "sunny-cloud": "y", "cloud": "w", "rain": "c", "snow": "w", "storm": "y",
           "fog": "w"}  # fmt: skip


def when(iso: str) -> str:
    if not iso:
        return ""
    t = datetime.fromisoformat(iso).astimezone()
    return f"{t:%H:%M %a %d %b}"


STALE = timedelta(hours=1)  # sources are fetched every 5 minutes, so this is a dozen failures in a row


def stale(fetched: str) -> list[Row]:
    """A red line with the last good fetch, when that was too long ago. Otherwise nothing."""
    if not fetched or datetime.now(UTC) - datetime.fromisoformat(fetched) < STALE:
        return []
    return [text(f" Out of date. Updated {when(fetched)}", "r")]


def clock(ms: int) -> str:
    """1:02:33, or 4:05 under an hour."""
    s = ms // 1000
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"


def wrapped(s: str, fg: str, width: int = W - 2) -> list[Row]:
    return [text(f" {line}", fg) for line in textwrap.wrap(s, width)]


def _bar(fill: int, fg: str) -> Row:
    """A bar 38 cells wide, ``fill`` of them lit."""
    return {"cells": [{"t": " ", "fg": "w", "bg": "k"}, {"t": "█" * fill, "fg": fg, "bg": "k"},
                      {"t": " " * (39 - fill), "fg": "w", "bg": "b"}]}  # fmt: skip


class Pages:
    def __init__(self, feeds: Feeds) -> None:
        self.feeds = feeds

    def tv_channels(self) -> list[str]:
        """The chosen channels the guide has, in the chosen order."""
        g = self.feeds.tv.guide.channels
        return [c for c in self.feeds.tv.channels if c in g]

    def shown(self, n: int) -> bool:
        """Whether the index, the Fastext keys and TV mode offer page n: switched on and set up.
        A page that's on but not set up still answers its number, with a note on setting it up."""
        f = self.feeds
        if n in SWITCHED and not f.page_on(SWITCHED[n]):
            return False
        return {
            WEATHER: bool(f.weather.place),
            TV: bool(f.tv.country),
            HOME: f.home.on,
            CHARTS: f.charts.on,
            RECIPES: f.mealie.on,
            BROADBAND: f.speedtest.on,
            ADBLOCK: f.adblock.on,
            DIARY: f.diary.on,
            SERVER: f.server.on,
            NOW: f.plex.on or f.jellyfin.on,
        }.get(n, True)

    def fast(self, *links: tuple[str, int]) -> list[tuple[str, int]]:
        """The first four of ``links`` that are shown, then Index for any keys left."""
        out = [link for link in links if self.shown(link[1])][:4]
        return out + [("Index", INDEX)] * (4 - len(out))

    def numbers(self) -> list[int]:
        out = [INDEX, *(n for n in SWITCHED if self.shown(n))]
        out += [TV + 1 + i for i in range(len(self.tv_channels()))] if self.shown(TV) else []
        for f in self.feeds.feeds:
            out += [f.page, *(f.page + 1 + i for i in range(len(f.stories)))]
        return sorted(set(out))

    def step(self, n: int, by: int) -> int:
        """The next page up (by=1) or down (by=-1) that exists, wrapping round."""
        nums = self.numbers()
        later = [p for p in nums if (p - n) * by > 0]
        if not later:
            return nums[0] if by > 0 else nums[-1]
        return min(later) if by > 0 else max(later)

    def _around(self, feed: Feed) -> tuple[Feed, Feed]:
        fs = self.feeds.feeds
        i = fs.index(feed)
        return fs[(i + 1) % len(fs)], fs[i - 1]

    def page(self, n: int) -> dict[str, Any] | None:
        switch = "tv" if TV <= n <= TV_LAST else SWITCHED.get(n)
        if switch and not self.feeds.page_on(switch):
            return None  # switched off on /settings
        if n == INDEX:
            return self.index()
        if n == WEATHER:
            return self.weather()
        if n == QUIZ:
            return self.quiz()
        if n == STARS:
            return self.stars()
        if n == GAMES:
            return self.games()
        if n == RECIPES:
            return self.recipes()
        if n == BROADBAND:
            return self.broadband()
        if n == ADBLOCK:
            return self.ad_blocking()
        if n == DIARY:
            return self.diary()
        if n == JOKES:
            return self.jokes()
        if n == SERVER:
            return self.server()
        if n == HISTORY:
            return self.history()
        if n == CHARTS:
            return self.charts()
        if n == HOME:
            return self.home()
        if n == NOW:
            return self.now_playing()
        chans = self.tv_channels()
        if n == TV:
            return self.listings()
        if TV < n <= TV + len(chans):
            return self.channel(chans[n - TV - 1], n)
        for f in self.feeds.feeds:
            if n == f.page:
                return self.section(f)
            if f.page < n <= f.page + len(f.stories):
                return self.story(f, n - f.page - 1)
        return None

    def index(self) -> dict[str, Any]:
        fs = self.feeds.feeds
        rows: list[Row] = (stale(fs[0].fetched) if fs and fs[0].stories else []) + [text(" TOP STORIES", "y")]
        if fs:
            rows += [r for i, s in enumerate(fs[0].stories[:4]) for r in entry(s.title, fs[0].page + 1 + i)]
        rows += [text(""), text(" SECTIONS", "y")]
        extra = [
            ("Weather", WEATHER),
            ("Horoscopes", STARS),
            ("Games", GAMES),
            ("Recipes", RECIPES),
            ("Broadband", BROADBAND),
            ("Ad Blocking", ADBLOCK),
            ("Diary", DIARY),
            ("Jokes", JOKES),
            ("Home Server", SERVER),
            ("On This Day", HISTORY),
            ("Pop Charts", CHARTS),
            ("TV", TV),
            ("Quiz", QUIZ),
            ("Home", HOME),
            ("Now Playing", NOW),
        ]
        sections = sorted([(f.name, f.page) for f in fs] + [e for e in extra if self.shown(e[1])], key=lambda s: s[1])
        rows += [
            {
                "go": page,
                "cells": [
                    {"t": f" {name.upper()} ".ljust(36, "."), "fg": "w", "bg": "k"},
                    {"t": f"{page:>3} ", "fg": "c", "bg": "k"},
                ],
            }
            for name, page in sections
        ]
        feeds = [(f.name, f.page) for f in fs]
        fast = self.fast(*feeds[:2], ("Weather", WEATHER), *feeds[2:])
        return {
            "page": INDEX,
            "subpages": split(self.feeds.brand.name, [], rows, top=logo(self.feeds.brand.name, self.feeds.brand.art())),
            "fastext": fast,
        }

    def weather(self) -> dict[str, Any]:
        w = self.feeds.weather
        fs = self.feeds.feeds
        fast = [*((f.name, f.page) for f in fs[:3])]
        fast += [("Index", INDEX)] * (4 - len(fast))
        if not w.place:
            body = wrapped("Set your town on the settings page (/settings) to see the weather here.", "w")
            return {"page": WEATHER, "subpages": split("Weather", [], body), "fastext": fast}
        f = w.forecast
        if f is None:
            body = wrapped(
                f"The forecast for {w.place['name']} arrives within a few minutes."
                + (f" The last try failed: {w.error}." if w.error else ""),
                "w",
            )
            return {"page": WEATHER, "subpages": split("Weather", [], body), "fastext": fast}
        words, pic = describe(f.code)
        if not f.is_day and pic in ("sun", "sunny-cloud"):
            words, pic = ("Clear", "moon") if pic == "sun" else ("Partly cloudy", "cloud")
        icon = encode(ICONS[pic])
        now = [f"NOW {f.temp:.0f}°C", words, f"Wind {f.wind:.0f} mph {f.wind_from}"]
        rows: list[Row] = [
            {
                "cells": [
                    {"t": f" {w.place['name']}".ljust(26)[:26], "fg": "c", "bg": "k"},
                    {"t": f"Updated {when(f.fetched)[:5]} ".rjust(14), "fg": "w", "bg": "k"},
                ]
            },
            *(stale(f.fetched) or [text("")]),
        ]
        for line, (txt, fg) in zip(icon, zip(now, "ywc", strict=True), strict=True):
            rows.append(
                {
                    "cells": [
                        {"t": " ", "fg": "w", "bg": "k"},
                        {"t": line, "fg": ICON_FG[pic], "bg": "k"},
                        {"t": f"  {txt}".ljust(W - 1 - len(line)), "fg": fg, "bg": "k"},
                    ]
                }
            )
        rows += [text(""), text(" DAY   FORECAST         HIGH  LOW  RAIN", "y")]
        for i, d in enumerate(f.days[:5]):
            day = "Today" if i == 0 else date.fromisoformat(d.date).strftime("%a")
            rows.append(
                text(
                    f" {day:<5} {describe(d.code)[0][:16]:<16} {d.high:>3.0f}° {d.low:>3.0f}°  {d.rain:>3}%",
                    "w" if i % 2 == 0 else "c",
                )
            )
        if f.sunrise:
            rows += [text(""), text(f" Sunrise {f.sunrise}   Sunset {f.sunset}", "y")]
        return {"page": WEATHER, "subpages": split("Weather", [], rows), "fastext": fast}

    def _tv_fast(self) -> list[tuple[str, int]]:
        fs = [(f.name, f.page) for f in self.feeds.feeds]
        return self.fast(*fs[:2], ("Weather", WEATHER), *fs[2:3], ("Index", INDEX))

    def listings(self) -> dict[str, Any]:
        tv = self.feeds.tv
        now = datetime.now(UTC)
        chans = self.tv_channels()
        if not tv.country:
            off = "TV listings are off. Pick a country on the settings page (/settings)."
            body: list[Row | list[Row]] = [*wrapped(off, "w")]
        elif not chans:
            body = [
                *wrapped(
                    "The TV guide arrives within a few minutes."
                    + (f" The last try failed: {tv.error}." if tv.error else ""),
                    "w",
                )
            ]
        else:
            body = [text(" ON NOW", "y")]
            for i, c in enumerate(chans):
                shows = tv.now_next(c, now)
                on = shows[0].title if shows else "-"
                body.append(entry(f"{c}: {on}", TV + 1 + i, "w" if i % 2 == 0 else "c"))
        return {"page": TV, "subpages": split("TV", [], body), "fastext": self._tv_fast()}

    def channel(self, name: str, n: int) -> dict[str, Any]:
        now = datetime.now(UTC)
        shows = self.feeds.tv.now_next(name, now)
        end = now + timedelta(hours=26)
        body: list[Row | list[Row]] = []
        for i, s in enumerate(s for s in shows if datetime.fromisoformat(s.start) < end):
            start = datetime.fromisoformat(s.start).astimezone()
            lines = textwrap.wrap(s.title, W - 8) or [""]
            fg = "w" if i % 2 == 0 else "c"
            group = [
                {
                    "cells": [
                        {"t": f" {start:%H:%M} ", "fg": "y", "bg": "k"},
                        {"t": f" {lines[0]}".ljust(W - 7), "fg": fg, "bg": "k"},
                    ]
                }
            ]
            group += [text(f"        {line}", fg) for line in lines[1:2]]
            body.append(group)
        if not body:
            body = [*wrapped("Nothing in the guide for the next day.", "w")]
        body.append([text(""), text(" Listings from epgshare01", "c")])
        chans = self.tv_channels()
        following = n + 1 if n - TV < len(chans) else TV
        return {
            "page": n,
            "subpages": split(name, [], body),
            "fastext": self.fast(("Next", following), ("TV", TV), ("Weather", WEATHER), ("Index", INDEX)),
        }

    def stars(self, day: date | None = None) -> dict[str, Any]:
        """Horoscopes: one subpage a sign, as teletext's turned over by themselves."""
        day = day or date.today()
        fast = self.fast(("Weather", WEATHER), ("TV", TV), ("Quiz", QUIZ), ("Index", INDEX))
        subs = []
        for i in range(len(SIGNS)):
            r = reading(i, day)
            rows: list[Row] = [band("Horoscopes", f"{i + 1}/{len(SIGNS)}"), text("")]
            rows += [{"dh": True, "cells": [{"t": f" {r.sign.upper()}".ljust(W), "fg": "y", "bg": "k"}]}]
            rows += [text(f" {r.dates}", "c"), text(""), *wrapped(r.text, "w"), text("")]
            rows += [text(f" Lucky number  {r.number}", "g")]
            colour = {"t": r.colour.ljust(W - 15), "fg": COLOURS[r.colour], "bg": "k"}
            rows += [{"cells": [{"t": " Lucky colour  ", "fg": "g", "bg": "k"}, colour]}]
            rows += [text(f" Your day      {'*' * r.stars}{'.' * (5 - r.stars)}", "y")]
            subs.append(rows)
        return {"page": STARS, "subpages": subs, "fastext": fast}

    def games(self, day: date | None = None) -> dict[str, Any]:
        """Button Basher: the editor's news, two reviews, letters and cheats, a subpage each."""
        i = issue(day or date.today())
        fast = self.fast(("Quiz", QUIZ), ("Stars", STARS), ("TV", TV), ("Weather", WEATHER), ("Index", INDEX))
        parts: list[list[Row]] = [[text(" THE NEWS", "g"), text(""), *wrapped(i.editorial, "w"), text(""),
                                   *wrapped("Reviews, letters and cheats follow. We made up every game.", "c")]
        ]  # fmt: skip
        for r in i.reviews:
            fill = round(r.score * 38 / 100)
            parts.append([text(" REVIEW", "g"), text(""), *wrapped(r.game.upper(), "y"), text(f" A {r.genre}", "c"),
                          text(""), *wrapped(r.text, "w"), text(""), *wrapped(r.verdict, "m"), text(""),
                          _bar(fill, "y"), text(f" {r.score}%", "y")])  # fmt: skip
        letters = [text(" LETTERS", "g")]
        for letter, who, answer in i.letters:
            letters += [text(""), *wrapped(letter, "w"), text(f" {who}", "c"), *wrapped(answer, "y")]
        cheats = [text(" CHEATS", "g")]
        for game, cheat in i.cheats:
            cheats += [text(""), *wrapped(game.upper(), "y"), *wrapped(cheat[0].upper() + cheat[1:], "w")]
        parts += [letters, cheats]
        subs = [[band("Button Basher", f"{n + 1}/{len(parts)}"), text(""), *p] for n, p in enumerate(parts)]
        return {"page": GAMES, "subpages": subs, "fastext": fast}

    def _not_yet(self, n: int, title: str, source: Source, setup: str) -> dict[str, Any]:
        """What a page says before its server has answered."""
        body = [*wrapped(f"Waiting for {source.LABEL}. This takes a few minutes." if source.on else setup, "w")]
        body += [text(""), *wrapped(f"Last try failed: {source.error}", "r")] if source.error else []
        fast = self.fast(("Weather", WEATHER), ("TV", TV), ("Quiz", QUIZ), ("Index", INDEX))
        return {"page": n, "subpages": split(title, [], [*body]), "fastext": fast}

    def recipes(self) -> dict[str, Any]:
        """Tonight's meal from Mealie: the ingredients, then the method."""
        m = self.feeds.mealie
        if not m.on or date.fromtimestamp(m.fetched) != date.today():  # never yesterday's tea
            setup = "Connect Mealie on the settings page (/settings) to see tonight's meal here."
            return self._not_yet(RECIPES, "Tonight's Tea", m, setup)
        subs = [sub for meal in m.meals for sub in self._meal(meal)]
        subs = subs or split("Tonight's Tea", [], [*wrapped("Nothing is on today's meal plan in Mealie.", "w")])
        fast = self.fast(("Home", HOME), ("Weather", WEATHER), ("TV", TV), ("Quiz", QUIZ), ("Index", INDEX))
        return {"page": RECIPES, "subpages": subs, "fastext": fast}

    @staticmethod
    def _meal(m: Meal) -> list[list[Row]]:
        name = wrapped(m.name, "y")[:3]
        body: list[Row | list[Row]] = [*wrapped(m.note, "w")]
        for line, heading in m.ingredients:
            rows = textwrap.wrap(line, W - 4) or [""]
            body.append([text(f" {line}", "g")] if heading
                        else [text(f" {'-' if i == 0 else ' '} {r}") for i, r in enumerate(rows)])  # fmt: skip
        subs = split("Tonight's Tea", [*name, *([text(f" {m.facts}", "c")] if m.facts else []), text("")], body)
        steps: list[Row | list[Row]] = []
        n = 0
        for line, heading in m.method:
            if heading:
                steps.append(text(f" {line}", "g"))
                continue
            n += 1
            rows = textwrap.wrap(line, W - 5) or [""]
            step = [{"cells": [{"t": f"{n if i == 0 else '':>3} ", "fg": "y", "bg": "k"},
                               {"t": r.ljust(W - 4), "fg": "w", "bg": "k"}]} for i, r in enumerate(rows)]  # fmt: skip
            steps += [step] if len(step) <= 12 else step  # a very long step may run over subpages
            steps.append(text(""))
        return subs + (split("Method", [*name, text("")], steps[:-1]) if n else [])

    def broadband(self) -> dict[str, Any]:
        """Speedtest Tracker: the latest test, then each day's average as bars."""
        s = self.feeds.speedtest
        if not s.on or not s.fetched:
            setup = "Connect Speedtest Tracker on the settings page (/settings) to see your broadband speeds here."
            return self._not_yet(BROADBAND, "Broadband", s, setup)
        fast = self.fast(("Ads", ADBLOCK), ("Home", HOME), ("Weather", WEATHER), ("TV", TV), ("Index", INDEX))
        if not s.latest:
            body: list[Row | list[Row]] = [*wrapped("No finished speed tests in the last 7 days.", "w")]
            return {"page": BROADBAND, "subpages": split("Broadband", [], body), "fastext": fast}
        head = [
            text(f" Download {s.latest.down:>8.1f} Mbps", "c"),
            text(f" Upload   {s.latest.up:>8.1f} Mbps", "g"),
            text(f" Ping     {s.latest.ping:>8.1f} ms", "y"),
            text(f" Tested {datetime.fromisoformat(s.latest.when):%H:%M %a %d %b}", "w"),
            text(""),
        ]

        def week(title: str, speeds: list[float], fg: str) -> list[Row]:
            most = max(speeds) or 1
            rows = [text(f" {title}, DAILY AVERAGE", "y")]
            for d, v in zip(s.days, speeds, strict=True):
                fill = max(round(27 * v / most), 1 if v else 0)
                rows.append({"cells": [{"t": f" {date.fromisoformat(d.when[:10]):%a} ", "fg": "w", "bg": "k"},
                                       {"t": "█" * fill, "fg": fg, "bg": "k"},
                                       {"t": f" {v:.0f}".ljust(W - 5 - fill), "fg": "w", "bg": "k"}]})  # fmt: skip
            return rows

        down, up = week("DOWNLOAD", [d.down for d in s.days], "c"), week("UPLOAD", [d.up for d in s.days], "g")
        a, b = split("Broadband", head, down)[0], split("Broadband", head, up)[0]
        a[0], b[0] = band("Broadband", "1/2"), band("Broadband", "2/2")
        return {"page": BROADBAND, "subpages": [a, b], "fastext": fast}

    def ad_blocking(self) -> dict[str, Any]:
        """AdGuard Home or Pi-hole: queries, the share blocked and, if asked for, the sites."""
        a = self.feeds.adblock
        if not a.on or not a.fetched:
            setup = "Connect AdGuard Home or Pi-hole on the settings page (/settings) to see your ad blocking here."
            return self._not_yet(ADBLOCK, "Ad Blocking", a, setup)
        share = min(a.blocked / a.queries, 1) if a.queries else 0
        body: list[Row | list[Row]] = [
            text(f" {a.period} on {a.LABEL}", "c"),
            text(""),
            text(f" Queries  {a.queries:>11,}", "w"),
            text(f" Blocked  {a.blocked:>11,}", "r"),
            text(""),
            _bar(round(38 * share), "r"),
            text(f" {share:.1%} blocked", "y"),
        ]
        if a.top:
            body += [text(""), text(" MOST BLOCKED", "y")]
            for i, (site, n) in enumerate(a.top):
                count = f"{n:,} "
                room = W - 2 - len(count)
                name = site if len(site) <= room else site[: room - 3] + "..."
                body.append({"cells": [{"t": f" {name}".ljust(W - len(count)), "fg": "wc"[i % 2], "bg": "k"},
                                       {"t": count, "fg": "g", "bg": "k"}]})  # fmt: skip
        fast = self.fast(("Speed", BROADBAND), ("Home", HOME), ("Weather", WEATHER), ("TV", TV), ("Index", INDEX))
        return {"page": ADBLOCK, "subpages": split("Ad Blocking", [], body), "fastext": fast}

    def diary(self) -> dict[str, Any]:
        """The next 7 days from the calendars set up on /settings."""
        d = self.feeds.diary
        fast = self.fast(("Weather", WEATHER), ("Home", HOME), ("Recipes", RECIPES), ("TV", TV), ("Index", INDEX))
        days = d.days()
        body: list[Row | list[Row]] = []
        for i, (day, events) in enumerate(days):
            now = datetime.now().astimezone()
            title = {0: "TODAY", 1: "TOMORROW"}.get((day.date() - now.date()).days, f"{day:%A}".upper())
            lines = []
            for e in events:
                at, what = Diary.line(e, day)
                for j, part in enumerate(textwrap.wrap(what, W - 11)[:3]):
                    lines.append({"cells": [{"t": f" {at if j == 0 else ''}".ljust(10), "fg": "c", "bg": "k"},
                                            {"t": part.ljust(W - 10), "fg": "w", "bg": "k"}]})  # fmt: skip
            # a day's title stays with its first line
            body += [text("")] if i else []
            body += [[text(f" {title}  {day.day} {day:%b}", "y"), lines[0]], *lines[1:]]
        if not body:
            waiting = d.on and not d.found
            msg = "Add a calendar's iCal address on the settings page (/settings) to see your next week here."
            if d.on:
                msg = (
                    "Waiting for your calendar. This takes a few minutes."
                    if waiting
                    else "Nothing on for the next 7 days."
                )
            body = [*wrapped(msg, "w")]
        if d.error:
            body += [text(""), *wrapped(f"Last try failed: {d.error}", "r")]
        return {"page": DIARY, "subpages": split("Diary", [], body), "fastext": fast}

    def jokes(self, day: date | None = None) -> dict[str, Any]:
        """Two jokes and a riddle a subpage, each answer hidden until Reveal."""
        parts = jokes_today(day or date.today())
        subs = []
        for i, jokes in enumerate(parts):
            rows: list[Row] = [band("Jokes & Riddles", f"{i + 1}/{len(parts)}"), text("")]
            for kind, question, answer in jokes:
                rows += [text(f" {kind.upper()}", "g"), *wrapped(question, "w")]
                rows += [{**r, "hide": True} for r in wrapped(answer, "y")]
                rows += [text("")]
            rows += [text(" Press REVEAL for the answers", "c")]
            subs.append(rows)
        fast = self.fast(("Games", GAMES), ("Quiz", QUIZ), ("Stars", STARS), ("Index", INDEX))
        return {"page": JOKES, "reveal": True, "subpages": subs, "fastext": fast}

    def server(self) -> dict[str, Any]:
        """Unraid: the array and what needs a look, then the disks, then the containers."""
        s = self.feeds.server
        if not s.on or not s.fetched:
            setup = "Connect Unraid on the settings page (/settings) to see your home server here."
            return self._not_yet(SERVER, "Home Server", s, setup)
        ok = s.state == "STARTED"

        def pair(label: str, value: str, fg: str = "w") -> Row:
            return {"cells": [{"t": f" {label}".ljust(14), "fg": "c", "bg": "k"},
                              {"t": value[: W - 14].ljust(W - 14), "fg": fg, "bg": "k"}]}  # fmt: skip

        rows: list[Row] = [pair("Server", s.name, "y")] if s.name else []
        rows += [pair("Array", s.state.replace("_", " ").capitalize(), "g" if ok else "r")]
        if s.boot:
            up = max(datetime.now(UTC) - s.boot, timedelta())
            hours = up.seconds // 3600
            rows += [pair("Up for", f"{up.days} days, {hours} hours" if up.days else f"{hours} hours")]
        rows += [pair("Processor", f"{s.cpu:.0f}%")] if s.cpu is not None else []
        rows += [pair("Memory", f"{s.memory:.0f}%")] if s.memory is not None else []
        if s.size:
            share = min(s.used / s.size, 1)
            rows += [
                text(""),
                text(f" {size(s.used)} used of {size(s.size)} ({share:.0%})", "w"),
                _bar(round(38 * share), "c"),
            ]
        stopped = [name for name, running in s.containers if not running]
        if s.containers:
            up_n = len(s.containers) - len(stopped)
            rows += [
                text(""),
                pair("Containers", f"{up_n} of {len(s.containers)} running", "g" if not stopped else "y"),
            ]
        bad = [d for d in s.disks if d.status != "DISK_OK" or d.errors]
        rows += [text(""), *wrapped("Look at: " + ", ".join(d.name for d in bad), "r")] if bad else []
        rows += [text(""), text(f" Updated {datetime.fromtimestamp(s.fetched):%H:%M}", "c")]
        parts: list[tuple[str, list[Row], list[Row | list[Row]]]] = [("Home Server", [], [*rows])]
        if s.disks:
            table: list[Row | list[Row]] = []
            for kind, title in KINDS.items():
                if group := [d for d in s.disks if d.kind == kind]:
                    table += [text("")] if table else []
                    lines = [text(f" {title.upper()}", "g")]
                    for d in group:
                        full = f"{d.used / d.size:.0%}" if d.size else "-"
                        temp = f"{d.temp}°C" if d.temp is not None else "asleep"
                        state = "Errors" if d.errors else "OK" if d.status == "DISK_OK" else "Check"
                        room = size(d.size) if d.size else ""
                        lines.append(
                            text(
                                f" {d.name[:11]:<11} {room:>7} {full:>4}  {temp:>6} {state}",
                                "w" if state == "OK" else "r",
                            )
                        )
                    table += [lines[:2], *lines[2:]]
            parts.append(("Disks", [], table))
        if s.containers:
            parts.append(("Containers", [], [
                {"cells": [{"t": f" {name}"[: W - 9].ljust(W - 9), "fg": "w", "bg": "k"},
                           {"t": ("running" if on else "stopped").ljust(9), "fg": "g" if on else "r", "bg": "k"}]}
                for name, on in s.containers]))  # fmt: skip
        subs = [sub for title, head, rows_ in parts for sub in split(title, head, rows_)]
        fast = self.fast(("Ads", ADBLOCK), ("Speed", BROADBAND), ("Home", HOME), ("Weather", WEATHER), ("Index", INDEX))
        return {"page": SERVER, "subpages": subs, "fastext": fast}

    def history(self) -> dict[str, Any]:
        """On This Day, oldest first, from Wikipedia."""
        h = self.feeds.history
        fast = self.fast(("Stars", STARS), ("Jokes", JOKES), ("Quiz", QUIZ), ("TV", TV), ("Index", INDEX))
        if h.day != date.today() or not h.events:
            msg = (
                "Nothing to show for today." if h.day == date.today() else "Today's page arrives within a few minutes."
            )
            body: list[Row | list[Row]] = [*wrapped(msg, "w")]
            body += [text(""), *wrapped(f"Last try failed: {h.error}", "r")] if h.error else []
            return {"page": HISTORY, "subpages": split("On This Day", [], body), "fastext": fast}
        body = []
        for i, (year, what) in enumerate(h.events):
            when_ = str(year) if year > 0 else f"{-year} BC"
            lines = textwrap.wrap(what, W - 8)[:7]
            rows = [{"cells": [{"t": f" {when_ if j == 0 else ''}".ljust(8), "fg": "y", "bg": "k"},
                               {"t": line.ljust(W - 8), "fg": "wc"[i % 2], "bg": "k"}]}
                    for j, line in enumerate(lines)]  # fmt: skip
            body.append([*rows, text("")])
        body.append(text(" From Wikipedia, CC BY-SA 4.0", "g"))
        day = date.today()
        head = [text(f" {day.day} {day:%B}", "g"), text("")]
        return {"page": HISTORY, "subpages": split("On This Day", head, body), "fastext": fast}

    def charts(self) -> dict[str, Any]:
        """Your pop charts: the week's top 10 songs, then the top 10 artists."""
        c = self.feeds.charts
        fast = self.fast(("Now Playing", NOW), ("Stars", STARS), ("TV", TV), ("Index", INDEX))
        if not c.on or not (c.tracks or c.artists):
            msg = f"Your charts from {c.label} arrive within a few minutes."
            if not c.on:
                msg = "Connect Last.fm or Libre.fm on the settings page (/settings) to see your own pop charts."
            body: list[Row | list[Row]] = [*wrapped(msg, "w")]
            if c.error:
                body += [text(""), *wrapped(f"Last try failed: {c.error}", "r")]
            return {"page": CHARTS, "subpages": split("Pop Charts", [], body), "fastext": fast}

        def place(i: int, name: str, plays: int) -> Row:
            count = f"{plays} plays " if plays != 1 else "1 play "
            return {"cells": [{"t": f"{i + 1:>3} ", "fg": "y", "bg": "k"},
                              {"t": name[: W - 5 - len(count)].ljust(W - 4 - len(count)), "fg": "w", "bg": "k"},
                              {"t": count, "fg": "g", "bg": "k"}]}  # fmt: skip

        songs: list[Row | list[Row]] = [[place(i, t.name, t.plays), text(f"     {t.artist}", "c")]
                                        for i, t in enumerate(c.tracks)]  # fmt: skip
        artists: list[Row | list[Row]] = [place(i, a.name, a.plays) for i, a in enumerate(c.artists)]
        head = [text(f" Your week on {c.label}, as {c.user}", "c"), text("")]
        subs = split("Top Songs", head, songs) if songs else []
        subs += split("Top Artists", head, artists) if artists else []
        return {"page": CHARTS, "subpages": subs, "fastext": fast}

    def quiz(self) -> dict[str, Any]:
        """The quiz's front page; the browser runs the game itself (see stevefax.js)."""
        rows: list[Row | list[Row]] = [
            *wrapped(
                "Ten questions, four answers each. Press the coloured key, or click the answer, "
                "that matches the one you think is right.",
                "w",
            ),
            text(""),
            *wrapped("Questions from Open Trivia DB.", "c"),
            text(""),
            text(" Press RED to start", "r"),
        ]
        return {
            "page": QUIZ,
            "quiz": True,
            "subpages": split("Fastext Quiz", [], rows),
            "fastext": self.fast(("Start", QUIZ), ("TV", TV), ("Weather", WEATHER), ("Index", INDEX)),
        }

    def home(self) -> dict[str, Any]:
        """Home Assistant: each chosen entity's name and state, two columns."""
        h = self.feeds.home
        fast = self.fast(("Weather", WEATHER), ("TV", TV), ("Quiz", QUIZ), ("Playing", NOW), ("Index", INDEX))
        if not h.on:
            body: list[Row | list[Row]] = [
                *wrapped("Connect Home Assistant on the settings page (/settings) to see your home here.", "w")
            ]
            return {"page": HOME, "subpages": split("Home", [], body), "fastext": fast}
        head = [text(f" Updated {when(h.fetched)[:5]}" if h.fetched else " Waiting for Home Assistant...", "c")]
        body = []
        for i, st in enumerate(h.states):
            shown, colour = value(st)
            shown, fg = shown[:16], "w" if i % 2 == 0 else "c"
            body.append(
                {
                    "cells": [
                        {"t": f" {st.name}"[: W - len(shown) - 2].ljust(W - len(shown) - 1), "fg": fg, "bg": "k"},
                        {"t": f"{shown} ", "fg": colour, "bg": "k"},
                    ]
                }
            )
        if h.error:
            body += [text(""), *wrapped(f"Last try failed: {h.error}", "r")]
        return {"page": HOME, "subpages": split("Home", head, body), "fastext": fast}

    def now_playing(self) -> dict[str, Any]:
        """Plex and Jellyfin: one subpage for each thing playing, its poster in block graphics on the left."""
        servers = [s for s in (self.feeds.plex, self.feeds.jellyfin) if s.on]
        playing = [(p, s.posters.get(p.thumb)) for s in servers for p in s.playing]
        fast = self.fast(("Home", HOME), ("Weather", WEATHER), ("TV", TV), ("Quiz", QUIZ), ("Index", INDEX))
        if not playing:
            msg = (f"Nothing is playing on {' or '.join(s.LABEL for s in servers)} right now." if servers
                   else "Connect Plex or Jellyfin on the settings page (/settings) to see what's playing.")  # fmt: skip
            body: list[Row | list[Row]] = [*wrapped(msg, "w")]
            for s in servers:
                if s.error:
                    body += [text(""), *wrapped(f"{s.LABEL}: last try failed: {s.error}", "r")]
            return {"page": NOW, "subpages": split("Now Playing", [], body), "fastext": fast}
        n = len(playing)
        subs = [self._playing(p, art, f"{i + 1}/{n}" if n > 1 else "") for i, (p, art) in enumerate(playing)]
        return {"page": NOW, "subpages": subs, "fastext": fast}

    @staticmethod
    def _playing(p: Any, art: list[list[dict[str, str]]] | None, sub: str) -> list[Row]:
        art = art or [[{"t": " " * 14, "fg": "w", "bg": "k"}]] * 14
        right: list[tuple[str, str]] = [(line, "y") for line in textwrap.wrap(p.title, 23)[:3]]
        right += [(line, "c") for line in textwrap.wrap(p.subtitle, 23)[:2]]
        right += [(p.detail, "w")] if p.detail else []
        right += [("", "w"), (p.user, "g"), (p.device, "w")]
        right += [(p.state.capitalize(), {"playing": "g", "paused": "r"}.get(p.state, "w"))]
        rows: list[Row] = [band("Now Playing", sub), text("")]
        for r in range(14):
            line, fg = right[r] if r < len(right) else ("", "w")
            rows.append({"cells": [{"t": " ", "fg": "w", "bg": "k"}, *art[r],
                                   {"t": f"  {line}"[:25].ljust(25), "fg": fg, "bg": "k"}]})  # fmt: skip
        rows.append(text(""))
        if p.duration:
            fill = round(38 * min(p.offset / p.duration, 1))
            rows.append(_bar(fill, "y"))
            left = f"{max(p.duration - p.offset, 0) // 60000} min left "
            spent = f" {clock(p.offset)} / {clock(p.duration)}"
            rows.append(text(spent + left.rjust(W - len(spent)), "c"))
        return rows

    def tour(self) -> list[int]:
        """The pages TV mode shows, in order: the index, the weather, then each section."""
        out = [INDEX, *(n for n in (WEATHER, DIARY, HOME) if self.shown(n))]
        out += [NOW] if self.shown(NOW) and (self.feeds.plex.playing or self.feeds.jellyfin.playing) else []
        out += [TV, *(TV + 1 + i for i in range(len(self.tv_channels())))] if self.shown(TV) else []
        for f in self.feeds.feeds:
            out += [f.page, *(f.page + 1 + i for i in range(len(f.stories)))]
        return out

    def section(self, f: Feed) -> dict[str, Any]:
        nxt, prev = self._around(f)
        if f.stories:
            body = [entry(s.title, f.page + 1 + i, "w" if i % 2 == 0 else "c") for i, s in enumerate(f.stories)]
        else:
            body = [
                *wrapped(
                    "No stories yet."
                    + (f" The last fetch failed: {f.error}" if f.error else " They arrive within a few minutes."),
                    "w",
                )
            ]
        return {
            "page": f.page,
            "subpages": split(f.name, stale(f.fetched) if f.stories else [], body),
            "fastext": [
                ("Headline", f.page + 1 if f.stories else f.page),
                (nxt.name, nxt.page),
                (prev.name, prev.page),
                ("Index", INDEX),
            ],
        }

    def story(self, f: Feed, i: int) -> dict[str, Any]:
        s: Story = f.stories[i]
        nxt, _ = self._around(f)
        head = [*stale(f.fetched), *wrapped(s.title, "y")]
        body = [text(""), *wrapped(s.summary, "w")] if s.summary else []
        if stamp := when(s.published):
            body += [text(""), text(f" {stamp}", "c")]
        following = f.page + 2 + i if i + 1 < len(f.stories) else f.page
        return {
            "page": f.page + 1 + i,
            "subpages": split(f.name, head, body),
            "fastext": [("Next", following), (f.name, f.page), (nxt.name, nxt.page), ("Index", INDEX)],
            "link": s.link,
        }
