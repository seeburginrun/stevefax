"""The games page, and the pages read from servers at home: Mealie, Speedtest Tracker, AdGuard Home, Pi-hole."""

import asyncio
import base64
import json
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import httpx
from fastapi.testclient import TestClient

from stevefax.app import create_app
from stevefax.feeds import Feeds, validate
from stevefax.pages import ADBLOCK, BROADBAND, GAMES, RECIPES, ROWS, Pages, height

SECRET = "s3cret-value"


def make(tmp_path: Path, handler: Callable[[httpx.Request], httpx.Response]) -> Feeds:
    return Feeds(tmp_path, transport=httpx.MockTransport(handler))


def read(feeds: Feeds, source: Any) -> None:
    async def go() -> None:
        async with httpx.AsyncClient(transport=feeds.transport) as client:
            await source.refresh(client, force=True)

    asyncio.run(go())


def lines(page: dict[str, Any] | None) -> list[list[str]]:
    """Each subpage's rows as text, after checking that every one fits the screen."""
    assert page is not None
    for sub in page["subpages"]:
        assert height(sub) <= ROWS
        assert all(sum(len(c["t"]) for c in r["cells"]) == 40 for r in sub)
    return [["".join(c["t"] for c in r["cells"]).strip() for r in sub] for sub in page["subpages"]]


def test_games_page_fits_every_day(tmp_path: Path) -> None:
    pages = Pages(make(tmp_path, lambda r: httpx.Response(404)))
    first = date(2027, 1, 1)
    for n in range(366):
        assert len(lines(pages.games(first + timedelta(days=n)))) == 5
    assert pages.games(first) == pages.games(first) != pages.games(first + timedelta(days=1))
    assert GAMES in pages.numbers()


RECIPE = {
    "name": "Sausage &amp; Bean Bake", "recipeServings": 4.0, "totalTime": "45 minutes",
    "recipeIngredient": [
        {"title": "For the bake", "display": "1½ tins <b>beans</b>"},
        {"title": None, "display": "¹/₂ onion"},
        {"display": "", "note": "a pinch of salt"},
    ],
    "recipeInstructions": [{"title": "", "text": "**Fry** the sausages."}, {"text": "word " * 200}],
}  # fmt: skip


def test_recipes(tmp_path: Path) -> None:
    plan: list[dict[str, Any]] = [
        {"entryType": "lunch", "title": "Soup", "text": "", "recipe": None},
        {"entryType": "dinner", "title": "", "text": "", "recipe": {"slug": "bean-bake"}},
    ]

    def handler(req: httpx.Request) -> httpx.Response:
        assert req.headers["authorization"] == f"Bearer {SECRET}"
        return httpx.Response(200, json=RECIPE if req.url.path == "/api/recipes/bean-bake" else plan)

    feeds = make(tmp_path, handler)
    pages, m = Pages(feeds), feeds.mealie
    assert not pages.shown(RECIPES) and "Connect Mealie" in json.dumps(pages.page(RECIPES))
    assert m.configure("mealie.local", SECRET) is not None
    assert m.configure("http://mealie.local/", SECRET) is None and pages.shown(RECIPES)
    assert "Waiting for Mealie" in json.dumps(pages.page(RECIPES))
    read(feeds, m)
    assert not m.error
    subs = lines(pages.page(RECIPES))
    assert "Sausage & Bean Bake" in subs[0] and "Serves 4, 45 minutes" in subs[0]
    assert ["For the bake", "- 1 1/2 tins beans", "- 1/2 onion", "- a pinch of salt"] == subs[0][-4:]
    assert "1 Fry the sausages." in subs[1] and len(subs) > 2 and "Soup" not in str(subs)
    m.fetched -= 86400  # Mealie stopped answering yesterday: its meal isn't tonight's
    assert "Sausage" not in json.dumps(pages.page(RECIPES))
    del plan[1]  # no dinner: the day's other meals
    read(feeds, m)
    assert "Soup" in lines(pages.page(RECIPES))[0]
    plan.clear()
    read(feeds, m)
    assert "Nothing is on" in str(lines(pages.page(RECIPES)))


def test_broadband(tmp_path: Path) -> None:
    asked: list[httpx.URL] = []

    def handler(req: httpx.Request) -> httpx.Response:
        asked.append(req.url)
        tests = [{"created_at": f"2026-12-{30 - n // 2} 1{n % 2}:05:00", "download": 62_500_000 - n * 1_000_000,
                  "upload": 5_000_000, "ping": 9.4} for n in range(14)]  # fmt: skip
        return httpx.Response(200, json={"data": tests})

    feeds = make(tmp_path, handler)
    s = feeds.speedtest
    assert s.configure("http://speed.local", SECRET) is None
    read(feeds, s)
    assert not s.error and asked[0].params["filter[status]"] == "completed"
    subs = lines(Pages(feeds).page(BROADBAND))
    assert "Download    500.0 Mbps" in subs[0] and "Ping          9.4 ms" in subs[0]
    assert len(s.days) == 7 and s.days[-1].down == 496 and subs[0][-1].startswith("Wed █") and "UPLOAD" in subs[1][7]
    feeds.set_switches({"broadband": False})
    read(feeds, s)
    assert len(asked) == 1 and Pages(feeds).page(BROADBAND) is None  # off stops the asking


def test_adguard(tmp_path: Path) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if req.headers["authorization"] != "Basic " + base64.b64encode(f"sam:{SECRET}".encode()).decode():
            return httpx.Response(403)
        if "recent" in req.url.params:
            return httpx.Response(400)  # this one keeps only 6 hours
        return httpx.Response(200, json={
            "time_units": "hours", "dns_queries": [1] * 6, "num_dns_queries": 2000, "num_blocked_filtering": 490,
            "num_replaced_safebrowsing": 10, "top_blocked_domains": [{"ads.example": 300}, {"x" * 60: 2}]})  # fmt: skip

    feeds = make(tmp_path, handler)
    a = feeds.adblock
    assert a.configure("http://dns.local", "wrong", service="adguard", user="sam", show_top=False) is None
    read(feeds, a)
    assert a.error == "AdGuard Home refused the password (403)"
    assert a.configure("http://dns.local", SECRET, service="adguard", user="sam", show_top=False) is None
    read(feeds, a)
    text = str(lines(Pages(feeds).page(ADBLOCK)))
    assert "Last 6 hours on AdGuard Home" in text and "25.0% blocked" in text and "ads.example" not in text
    assert a.top == []  # the names are thrown away, not only hidden
    assert a.configure("http://dns.local", "", service="adguard", user="sam", show_top=True) is None
    read(feeds, a)
    assert "ads.example" in str(lines(Pages(feeds).page(ADBLOCK)))
    assert a.configure("http://dns.local", "", service="pihole", user="", show_top=True) is not None
    assert a.service == "adguard"  # another server never gets this one's password


def test_pihole(tmp_path: Path) -> None:
    calls: list[tuple[str, str]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.method, req.url.path))
        if req.method == "POST":
            good = json.loads(req.content)["password"] == SECRET
            return httpx.Response(200 if good else 401, json={"session": {"sid": "sid1" if good else None}})
        assert req.headers["x-ftl-sid"] == "sid1"
        if req.method == "DELETE":
            return httpx.Response(204)
        if req.url.path == "/api/stats/summary":
            return httpx.Response(200, json={"queries": {"total": 10, "blocked": 4}})
        return httpx.Response(500)

    feeds = make(tmp_path, handler)
    a = feeds.adblock
    assert a.configure("http://pi.hole", SECRET, service="pihole", user="", show_top=False) is None
    read(feeds, a)
    assert (a.error, a.queries, a.blocked) == ("", 10, 4)
    assert calls == [("POST", "/api/auth"), ("GET", "/api/stats/summary"), ("DELETE", "/api/auth")]
    a.configure("http://pi.hole", "", service="pihole", user="", show_top=True)
    read(feeds, a)
    assert a.error == "HTTP 500" and calls[-1][0] == "DELETE"  # signs out after a failure too


def test_secrets_and_settings_forms(tmp_path: Path) -> None:
    feeds = make(tmp_path, lambda r: httpx.Response(302, headers={"location": "http://elsewhere.example/"}))
    with TestClient(create_app(tmp_path, start_loop=False, feeds=feeds)) as c:
        for key in ("mealie", "speedtest", "adblock"):
            source = getattr(feeds, key)
            url = f"/settings/{key}"
            assert c.post(url, headers={"origin": "http://evil.example"}).status_code == 403
            r = c.post(url, data={"url": "http://a.local", "token": SECRET}, follow_redirects=False)
            assert r.headers["location"] == f"/settings#{key}" and source.error == "HTTP 302"  # not followed
            r = c.post(url, data={"url": "http://b.local"}, follow_redirects=False)
            assert (
                "error=" in r.headers["location"] and source.url == "http://a.local"
            )  # a new address needs the secret
            assert Feeds(tmp_path).__dict__[key].token == SECRET
            c.post(url, data={"url": ""})
            assert source.token == "" == json.loads((tmp_path / "settings.json").read_text())[key]["token"]
            c.post(url, data={"url": "http://a.local", "token": SECRET})
        assert SECRET not in c.get("/settings").text
        assert all(SECRET not in c.get(f"/api/page/{n}").text for n in range(471, 475))


def test_older_tokens_never_follow_a_new_address(tmp_path: Path) -> None:
    feeds = make(tmp_path, lambda r: httpx.Response(404))
    for part, rest in ((feeds.home, [["sensor.a"]]), (feeds.plex, []), (feeds.jellyfin, [])):
        assert part.configure("http://a.local", SECRET, *rest) is None
        assert "enter the token again" in str(part.configure("http://b.local", "", *rest))
        assert (part.url, part.token) == ("http://a.local", SECRET)
        assert part.configure("http://a.local/", "", *rest) is None and part.token == SECRET
        assert part.configure("http://b.local", "new", *rest) is None and part.token == "new"


def test_new_pages_clash_with_no_feed() -> None:
    """Every address a feed could have before these pages came is still allowed."""
    assert validate("a", "http://a.example", 440, []) is None and validate("a", "http://a.example", 481, []) is None
    assert "horoscopes" in str(validate("a", "http://a.example", 475, []))
