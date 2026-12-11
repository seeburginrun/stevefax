"""Teletext pages built from the feeds.

A page is 24 rows of 40 characters. Row 0 (the header with the page number and clock) and row
23 (the four coloured Fastext links) are drawn by the browser; a page here is rows 1 to 22.
Each row is a list of cells ``{"t": text, "fg": colour, "bg": colour}``, and ``"dh": true``
makes it double height (it then fills two rows), and ``"go": n`` makes the row a link to
page n. Colours are the teletext eight:
k (black), r, g, y, b, m, c, w.
"""

import textwrap
from datetime import datetime
from typing import Any

from stevefax.feeds import Feed, Feeds, Story

W = 40
ROWS = 22  # rows 1-22
INDEX = 100

Row = dict[str, Any]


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


def split(title: str, head: list[Row], body: list[Row | list[Row]]) -> list[list[Row]]:
    """Subpages: the band and ``head`` on each, ``body`` spread over as many as needed. A list
    inside ``body`` is a group of rows that stays on one subpage."""
    per = ROWS - 3 - height(head)  # the band (2) and a blank row (1)
    chunks: list[list[Row]] = [[]]
    for item in body:
        group = item if isinstance(item, list) else [item]
        if chunks[-1] and height(chunks[-1]) + height(group) > per:
            chunks.append([])
        chunks[-1] += group
    n = len(chunks)
    return [[band(title, f"{i + 1}/{n}" if n > 1 else ""), text(""), *head, *c] for i, c in enumerate(chunks)]


def when(iso: str) -> str:
    if not iso:
        return ""
    t = datetime.fromisoformat(iso).astimezone()
    return f"{t:%H:%M %a %d %b}"


def wrapped(s: str, fg: str, width: int = W - 2) -> list[Row]:
    return [text(f" {line}", fg) for line in textwrap.wrap(s, width)]


class Pages:
    def __init__(self, feeds: Feeds) -> None:
        self.feeds = feeds

    def numbers(self) -> list[int]:
        out = [INDEX]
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
        if n == INDEX:
            return self.index()
        for f in self.feeds.feeds:
            if n == f.page:
                return self.section(f)
            if f.page < n <= f.page + len(f.stories):
                return self.story(f, n - f.page - 1)
        return None

    def index(self) -> dict[str, Any]:
        fs = self.feeds.feeds
        rows: list[Row] = [text(" TOP STORIES", "y")]
        if fs:
            rows += [r for i, s in enumerate(fs[0].stories[:5]) for r in entry(s.title, fs[0].page + 1 + i)]
        rows += [text(""), text(" SECTIONS", "y")]
        rows += [
            {
                "go": f.page,
                "cells": [
                    {"t": f" {f.name.upper()} ".ljust(36, "."), "fg": "w", "bg": "k"},
                    {"t": f"{f.page:>3} ", "fg": "c", "bg": "k"},
                ],
            }
            for f in fs
        ]
        fast = [(f.name, f.page) for f in fs[:4]]
        fast += [("Index", INDEX)] * (4 - len(fast))
        return {"page": INDEX, "subpages": split("stevefax", [], rows), "fastext": fast}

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
            "subpages": split(f.name, [], body),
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
        head = wrapped(s.title, "y")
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
