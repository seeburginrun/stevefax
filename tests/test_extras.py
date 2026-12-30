import gzip
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx

from stevefax.feeds import Feeds, Story, validate
from stevefax.mosaic import FULL, LEFT, RIGHT, cell, encode, word
from stevefax.pages import ROWS, Pages, height
from stevefax.tv import parse as parse_guide
from stevefax.tv import xmltv_time
from stevefax.weather import compass, describe

FORECAST = {
    "current": {"temperature_2m": 6.6, "weather_code": 61, "wind_speed_10m": 12.4, "wind_direction_10m": 225},
    "daily": {
        "time": ["2026-12-11", "2026-12-12", "2026-12-13"],
        "weather_code": [61, 2, 0],
        "temperature_2m_max": [8.1, 9.0, 7.2],
        "temperature_2m_min": [3.2, 4.4, 1.0],
        "precipitation_probability_max": [80, 20, None],
        "sunrise": ["2026-12-11T08:01"],
        "sunset": ["2026-12-11T15:53"],
    },
}
GUIDE = b"""<?xml version="1.0"?><tv>
<channel id="1"><display-name>BBC One Yorks HD</display-name></channel>
<channel id="2"><display-name>BBC One Yorks HD</display-name></channel>
<channel id="3"><display-name>Film4</display-name></channel>
<programme channel="1" start="20261211190000 +0000" stop="20261211200000 +0000"><title>Old</title></programme>
<programme channel="2" start="20261211200000 +0000" stop="20261211210000 +0000"><title>Look North</title></programme>
<programme channel="2" start="20261211210000 +0000" stop="20261211223000 +0000"><title>A Very Long Drama Title That Goes On</title></programme>
<programme channel="3" start="20261211200000 +0100" stop="20261211220000 +0100"><title>Film</title></programme>
</tv>"""


def test_mosaic_cells() -> None:
    assert [cell(0), cell(63), cell(21), cell(42)] == [" ", FULL, LEFT, RIGHT]
    assert cell(1) == "\U0001fb00" and cell(62) == "\U0001fb3b"  # the first and last sextants
    assert encode(["##", "##", "##"]) == [FULL]
    assert len({len(r) for r in encode(word("stevefax"))}) == 1 and len(encode(word("stevefax"))) == 3


def test_weather_words() -> None:
    assert describe(61) == ("Light rain", "rain") and describe(999)[0] == "Unknown"
    assert compass(225) == "SW" and compass(359) == "N"


def test_reserved_pages() -> None:
    assert "weather" in (validate("X", "https://x.test", 380, []) or "")
    assert "TV listings" in (validate("X", "https://x.test", 610, []) or "")
    assert validate("X", "https://x.test", 630, []) is None


def test_guide_takes_the_fuller_duplicate_and_the_window() -> None:
    now = datetime(2026, 12, 11, 20, 30, tzinfo=UTC)
    g = parse_guide(GUIDE, ["BBC One Yorks HD", "Film4", "Missing"], now)
    assert [s.title for s in g.channels["BBC One Yorks HD"]] == ["Look North", "A Very Long Drama Title That Goes On"]
    assert g.channels["Film4"][0].start == "2026-12-11T19:00:00+00:00"  # +0100 turned into UTC
    assert "Missing" not in g.channels and g.names == ["BBC One Yorks HD", "Film4"]
    assert xmltv_time("20261211200000 -0500") == datetime(2026, 12, 12, 1, 0, tzinfo=UTC)


async def test_weather_and_tv_pages(tmp_path: Path) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        if "geocoding" in req.url.host:
            return httpx.Response(
                200, json={"results": [{"name": "Testville", "latitude": 53.8008, "longitude": -1.5491}]}
            )
        if "open-meteo" in req.url.host:
            return httpx.Response(200, json=FORECAST)
        if "epgshare01" in req.url.host:
            return httpx.Response(200, content=gzip.compress(GUIDE))  # the guide comes gzipped
        return httpx.Response(404)

    feeds = Feeds(tmp_path, transport=httpx.MockTransport(handler))
    feeds.feeds = []
    async with httpx.AsyncClient(transport=feeds.transport) as c:
        assert await feeds.weather.set_town(c, "Testville") is None
        feeds.tv.configure("GB", ["BBC One Yorks HD", "Film4"])
        await feeds.weather.refresh(c)
        await feeds.tv.refresh(c, now=datetime.now(UTC), force=True)
    assert json.loads((tmp_path / "settings.json").read_text())["weather"]["lat"] == 53.8  # rounded
    pages = Pages(feeds)
    fetched = feeds.weather.forecast.fetched
    assert "Out of date" not in json.dumps(pages.page(400))
    feeds.weather.forecast.fetched = "2026-12-11T14:05:00+00:00"
    assert "Out of date" in json.dumps(pages.page(400)) and height(pages.page(400)["subpages"][0]) <= ROWS
    feeds.weather.forecast.fetched = fetched
    w = pages.page(400)
    rows = ["".join(c["t"] for c in r["cells"]) for r in w["subpages"][0]]
    assert any("NOW 7°C" in r for r in rows) and any("Light rain" in r for r in rows)
    assert all(sum(len(c["t"]) for c in r["cells"]) == 40 for r in w["subpages"][0])
    assert 601 in pages.numbers() and 602 in pages.numbers() and 400 in pages.tour()


def test_quiz_parse_and_round(tmp_path: Path) -> None:
    import random

    from stevefax.quiz import OWN, Quiz, parse

    qs = parse({"results": [
        {"type": "multiple", "question": "What%20is%201%2B1%3F", "correct_answer": "2",
         "incorrect_answers": ["1", "3", "4"], "category": "Maths"},
        {"type": "boolean", "question": "x", "correct_answer": "True", "incorrect_answers": ["False"]},
    ]})  # fmt: skip
    assert [(q.q, q.right) for q in qs] == [("What is 1+1?", "2")]
    quiz = Quiz(tmp_path)
    r = quiz.round(random.Random(1))  # empty pool: stevefax's own questions
    assert len(r) == 10 and {x["q"] for x in r} <= {q.q for q in OWN}
    for x in r:
        assert len(x["answers"]) == 4 and 0 <= x["right"] < 4


def test_quiz_api(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from stevefax.app import create_app

    with TestClient(create_app(tmp_path, start_loop=False)) as c:
        assert c.get("/api/page/700").json()["quiz"] is True
        assert len(c.get("/api/quiz").json()["questions"]) == 10


STATES = [
    {
        "entity_id": "sensor.lounge_temp",
        "state": "20.53",
        "attributes": {"friendly_name": "Lounge", "unit_of_measurement": "°C"},
    },  # noqa: E501
    {"entity_id": "light.hall", "state": "on", "attributes": {"friendly_name": "Hall light"}},
    {"entity_id": "sensor.other", "state": "1", "attributes": {}},
]


def test_home_assistant_page(tmp_path: Path) -> None:
    import asyncio

    from stevefax.ha import Home

    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["auth"] = req.headers["authorization"]
        return httpx.Response(200, json=STATES)

    feeds = Feeds(tmp_path, transport=httpx.MockTransport(handler))
    h = feeds.home
    assert h.configure("ftp://x", "", []) is not None
    assert h.configure("http://ha:8123", "", ["Bad Entity"]) is not None
    assert h.configure("http://ha:8123/", "tok", ["sensor.lounge_temp", "light.hall", "switch.gone"]) is None

    async def go() -> None:
        async with httpx.AsyncClient(transport=feeds.transport) as c:
            await h.refresh(c)

    asyncio.run(go())
    assert seen["auth"] == "Bearer tok"
    page = Pages(feeds).page(800)
    assert page is not None
    lines = ["".join(c["t"] for c in r["cells"]) for r in page["subpages"][0]]
    assert any("Lounge" in s and s.endswith("20.5 °C ") for s in lines)
    assert any("Hall light" in s and "On" in s for s in lines)
    assert any("switch.gone" in s and "Not found" in s for s in lines)
    assert all(len(s) == 40 for s in lines if not s.startswith(" HOME"))
    # the token is kept, and an empty token field keeps it
    assert h.configure("http://ha:8123", "", ["light.hall"]) is None
    assert Home(tmp_path).token == "tok" and Home(tmp_path).flash_token == h.flash_token


def test_flash_api(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from stevefax.app import create_app

    with TestClient(create_app(tmp_path, start_loop=False)) as c:
        token = c.app.state.feeds.home.flash_token
        assert c.post("/api/flash", json={"text": "hi"}).status_code == 401
        assert c.post("/api/flash", json={"text": "hi"}, headers={"Authorization": "Bearer nope"}).status_code == 401
        auth = {"Authorization": f"Bearer {token}"}
        assert c.post("/api/flash", json={"title": "Door", "text": "Someone's here"}, headers=auth).status_code == 200
        f = c.get("/api/flash").json()
        assert f["title"] == "Door" and f["text"] == "Someone's here" and "until" not in f
        assert token not in c.get("/settings").text  # the page never shows it
        # a flash still showing comes back after a restart
        with TestClient(create_app(tmp_path, start_loop=False)) as c2:
            assert c2.get("/api/flash").json()["text"] == "Someone's here"
        assert c.post("/api/flash", json={"text": ""}, headers=auth).status_code == 200
        assert c.get("/api/flash").json() == {}
    with TestClient(create_app(tmp_path, start_loop=False)) as c:
        assert c.get("/api/flash").json() == {}  # a cleared flash stays cleared


def test_picture_to_block_graphics() -> None:
    from PIL import Image

    from stevefax.mosaic import picture

    img = Image.new("RGB", (40, 60), (255, 0, 0))
    img.paste((0, 0, 255), (0, 30, 40, 60))  # top half red, bottom half blue
    art = picture(img, 4, 4)
    assert len(art) == 4 and all(sum(len(c["t"]) for c in row) == 4 for row in art)
    assert art[0] == [{"t": "    ", "fg": "r", "bg": "r"}] and art[3][0]["bg"] == "b"


SESSION = {
    "type": "episode", "title": "Sleepytime", "grandparentTitle": "Bluey", "parentIndex": 2, "index": 5,
    "grandparentThumb": "/library/metadata/1/thumb/1", "viewOffset": 60000, "duration": 420000,
    "sessionKey": "7", "ratingKey": "99", "User": {"title": "Sam"},
    "Player": {"title": "Living Room", "state": "playing"},
}  # fmt: skip


def test_plex_now_playing_and_start_flash(tmp_path: Path) -> None:
    import asyncio
    import io

    from PIL import Image

    sessions: list[dict] = []
    buf = io.BytesIO()
    Image.new("RGB", (112, 168), (255, 255, 0)).save(buf, "JPEG")

    def handler(req: httpx.Request) -> httpx.Response:
        assert req.headers["x-plex-token"] == "tok"
        if req.url.path == "/status/sessions":
            return httpx.Response(200, json={"MediaContainer": {"size": len(sessions), "Metadata": sessions}})
        return httpx.Response(200, content=buf.getvalue(), headers={"content-type": "image/jpeg"})

    feeds = Feeds(tmp_path, transport=httpx.MockTransport(handler))
    assert feeds.plex.configure("http://plex:32400", "tok") is None

    async def go() -> None:
        async with httpx.AsyncClient(transport=feeds.transport) as c:
            await feeds.plex.refresh(c)

    asyncio.run(go())  # nothing playing at the first look
    sessions.append(SESSION)
    asyncio.run(go())
    assert feeds.flash["text"] == "Sam is watching Bluey S02 E05: Sleepytime"
    page = Pages(feeds).page(850)
    assert page is not None
    lines = ["".join(c["t"] for c in r["cells"]) for r in page["subpages"][0]]
    assert all(len(s) == 40 for s in lines[1:])
    assert "Sleepytime" in lines[2] and "Bluey" in lines[3] and "S02 E05" in lines[4]
    assert page["subpages"][0][2]["cells"][1] == {"t": " " * 14, "fg": "y", "bg": "y"}  # a yellow poster
    assert lines[-1].startswith(" 1:00 / 7:00") and lines[-1].endswith("6 min left ")
    feeds.flash.clear()
    asyncio.run(go())  # still the same thing: no second flash
    assert feeds.flash == {}


def test_screens_switched_from_settings(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from stevefax.app import create_app

    with TestClient(create_app(tmp_path, start_loop=False)) as c:
        assert c.get("/api/screen?name=kitchen&kiosk=1").json() == {
            "remote": False,
            "controls": False,
            "brand": "stevefax",
        }
        assert c.get("/api/screen").json() == {"remote": True, "controls": True, "brand": "stevefax"}
        assert c.get("/api/screen?name=Bad%20Name!").json() == {
            "remote": True,
            "controls": True,
            "brand": "stevefax",
        }  # as default
        assert "kitchen" in c.get("/settings").text
        c.post("/settings/screen", data={"name": "kitchen", "remote": "1"})
        assert c.get("/api/screen?name=kitchen&kiosk=1").json() == {
            "remote": True,
            "controls": False,
            "brand": "stevefax",
        }
        c.post("/settings/screen", data={"name": "kitchen", "forget": "1"})
        assert "kitchen" not in c.app.state.feeds.screens.screens


def test_screen_options_fixed_from_settings(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from stevefax.app import create_app

    with TestClient(create_app(tmp_path, start_loop=False)) as c:
        c.get("/api/screen?name=kitchen&kiosk=1")
        c.post("/settings/screen", data={"name": "kitchen", "crt": "on", "shape": "fill", "style": "synth",
                                         "tv": "", "music": "loud"})  # fmt: skip
        s = c.get("/api/screen?name=kitchen").json()
        assert s == {
            "remote": False,
            "controls": False,
            "crt": "on",
            "shape": "fill",
            "style": "synth",
            "brand": "stevefax",
        }
        assert "<option selected>synth</option>" in c.get("/settings").text


async def test_tv_guide_gzip_bomb_is_refused(tmp_path: Path, monkeypatch) -> None:
    import stevefax.tv

    monkeypatch.setattr(stevefax.tv, "MAX_XML", 1000)
    bomb = gzip.compress(b" " * 100_000)  # small packed, too big unpacked
    feeds = Feeds(tmp_path, transport=httpx.MockTransport(lambda r: httpx.Response(200, content=bomb)))
    async with httpx.AsyncClient(transport=feeds.transport) as c:
        await feeds.tv.refresh(c, now=datetime.now(UTC), force=True)
    assert feeds.tv.error == "ValueError" and not feeds.tv.guide.channels


def test_demo_data_makes_fake_pages(tmp_path: Path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "demo_data", Path(__file__).parent.parent / "scripts" / "demo_data.py"
    )
    assert spec and spec.loader
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    demo.write(tmp_path)
    pages = Pages(Feeds(tmp_path))
    text = json.dumps(pages.page(100))
    assert "Half-Life 3" in text and 601 in pages.numbers() and "FAKE ONE" in json.dumps(pages.page(601))


def test_page_switches(tmp_path: Path) -> None:
    import asyncio

    from fastapi.testclient import TestClient

    from stevefax.app import create_app

    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req.url.host)
        return httpx.Response(200, json=STATES)

    feeds = Feeds(tmp_path, transport=httpx.MockTransport(handler))
    feeds.feeds = []
    feeds.add("Games", "https://example.test/games.xml", 630)  # next to TV's 600-629, not part of it
    feeds.feeds[-1].stories = [Story("A story", "")]
    assert feeds.home.configure("http://ha:8123", "tok", ["sensor.lounge_temp"]) is None
    pages = Pages(feeds)

    def sections() -> str:
        return json.dumps(pages.page(100))

    # every page starts on, but Weather only shows on the index once a town is set
    assert "QUIZ" in sections() and "HOME" in sections() and "WEATHER" not in sections()
    assert pages.page(400) is not None  # its number still explains how to set it up

    with TestClient(create_app(tmp_path, start_loop=False, feeds=feeds)) as c:
        assert "name=on value=quiz checked" in c.get("/settings").text
        r = c.post("/settings/pages", data={"on": ["weather", "now"]}, follow_redirects=False)
        assert r.status_code == 303
        assert c.get("/api/page/700").status_code == 404 and c.get("/api/page/800").status_code == 404

    text = sections()
    assert "QUIZ" not in text and "HOME" not in text and "TV" not in text
    assert all(n not in pages.numbers() for n in (600, 700, 800)) and 700 not in pages.tour()
    assert all(n not in (700, 800) for _, n in pages.page(100)["fastext"])
    assert pages.page(630) is not None and pages.page(601) is None  # the feed stays, TV's pages go

    async def go() -> None:
        async with httpx.AsyncClient(transport=feeds.transport) as c:
            await feeds.home.refresh(c)

    asyncio.run(go())
    assert calls == []  # Home Assistant isn't asked while its page is off
    assert Feeds(tmp_path).switches == {
        "weather": True,
        "stars": False,
        "games": False,
        "recipes": False,
        "broadband": False,
        "adblock": False,
        "diary": False,
        "jokes": False,
        "server": False,
        "history": False,
        "charts": False,
        "tv": False,
        "quiz": False,
        "home": False,
        "now": True,
    }


JELLYFIN_SESSION = {
    "Id": "s1", "UserName": "Sam", "DeviceName": "Living Room",
    "PlayState": {"PositionTicks": 600_000_000, "IsPaused": False},
    "NowPlayingItem": {"Name": "Sleepytime", "Id": "ep1", "Type": "Episode", "SeriesName": "Bluey",
                       "SeriesId": "show1", "ParentIndexNumber": 2, "IndexNumber": 5, "RunTimeTicks": 4_200_000_000},
}  # fmt: skip


def test_jellyfin_now_playing_beside_plex(tmp_path: Path) -> None:
    import asyncio
    import io

    from PIL import Image

    sessions: list[dict] = [{"Id": "idle", "UserName": "Kim"}]  # a session with nothing playing is skipped
    buf = io.BytesIO()
    Image.new("RGB", (112, 168), (0, 255, 255)).save(buf, "JPEG")
    asked: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        assert req.headers["authorization"] == 'MediaBrowser Token="key"'
        asked.append(req.url.path)
        if req.url.path == "/Sessions":
            return httpx.Response(200, json=sessions)
        return httpx.Response(200, content=buf.getvalue(), headers={"content-type": "image/jpeg"})

    feeds = Feeds(tmp_path, transport=httpx.MockTransport(handler))
    assert feeds.jellyfin.configure("jellyfin:8096", "key") is not None  # no http://
    assert feeds.jellyfin.configure("http://jellyfin:8096/", "key") is None

    async def go() -> None:
        async with httpx.AsyncClient(transport=feeds.transport) as c:
            await feeds.jellyfin.refresh(c)

    asyncio.run(go())
    assert "Nothing is playing on Jellyfin" in json.dumps(Pages(feeds).page(850))
    sessions.append(JELLYFIN_SESSION)
    asyncio.run(go())
    assert feeds.flash["text"] == "Sam is watching Bluey S02 E05: Sleepytime"
    assert "/Items/show1/Images/Primary" in asked  # the show's poster, not the episode's
    page = Pages(feeds).page(850)
    assert page is not None
    lines = ["".join(c["t"] for c in r["cells"]) for r in page["subpages"][0]]
    assert "Sleepytime" in lines[2] and "Bluey" in lines[3] and "S02 E05" in lines[4]
    assert page["subpages"][0][2]["cells"][1] == {"t": " " * 14, "fg": "c", "bg": "c"}  # a cyan poster
    assert lines[-1].startswith(" 1:00 / 7:00")
    assert 850 in Pages(feeds).tour()
    feeds.set_switches({"now": False})
    assert not feeds.jellyfin.on and not feeds.plex.on


def test_name_and_icon(tmp_path: Path) -> None:
    import io

    from fastapi.testclient import TestClient
    from PIL import Image

    from stevefax.app import create_app

    png = io.BytesIO()
    Image.new("RGB", (64, 64), (255, 0, 0)).save(png, "PNG")
    with TestClient(create_app(tmp_path, start_loop=False)) as c:
        assert "<title>stevefax</title>" in c.get("/").text
        assert (
            "error="
            in c.post("/settings/name", data={"name": "Way too long a name"}, follow_redirects=False).headers[
                "location"
            ]
        )
        assert c.post("/settings/name", data={"name": "  Burgin   Text "}).status_code == 200
        assert "<title>Burgin Text</title>" in c.get("/").text
        assert c.get("/api/screen").json()["brand"] == "Burgin Text"
        logo = c.get("/api/page/100").json()["subpages"][0][:3]
        assert all(sum(len(cell["t"]) for cell in r["cells"]) == 40 for r in logo)
        bad = c.post("/settings/icon", files={"icon": ("x.png", b"not a picture", "image/png")}, follow_redirects=False)
        assert "error=" in bad.headers["location"]
        assert c.post("/settings/icon", files={"icon": ("red.png", png.getvalue(), "image/png")}).status_code == 200
        assert 'href="/icon.png?v=' in c.get("/").text and 'href="/icon.png?v=' in c.get("/settings").text
        assert Image.open(io.BytesIO(c.get("/icon.png").content)).size == (512, 512)
        m = c.get("/manifest.webmanifest").json()
        assert m["name"] == "Burgin Text" and m["icons"][0]["src"].startswith("/icon.png?v=")
        assert m["display"] == "standalone" and '<link rel="manifest"' in c.get("/").text
        logo = c.get("/api/page/100").json()["subpages"][0][:3]
        assert logo[0]["cells"][1]["bg"] == "r"  # the red picture, where Steve was
        assert all(sum(len(cell["t"]) for cell in r["cells"]) == 40 for r in logo)
        assert c.post("/settings/icon/clear").status_code == 200
        assert "/static/favicon.svg" in c.get("/").text
        assert c.post("/settings/name", data={"name": ""}).status_code == 200  # empty: back to stevefax
        assert "<title>stevefax</title>" in c.get("/").text


def test_sign_in_for_settings(tmp_path: Path, monkeypatch) -> None:
    import sys

    from fastapi.testclient import TestClient

    from stevefax import app as app_module
    from stevefax.app import create_app

    with TestClient(create_app(tmp_path, start_loop=False)) as c:
        token = c.app.state.feeds.home.flash_token
        page = c.get("/settings").text  # open until a password is set, and the token stays hidden
        assert "No sign-in" in page and token not in page
        bad = c.post("/settings/password", data={"new": "short", "repeat": "short"}, follow_redirects=False)
        assert "error=" in bad.headers["location"]
        bad = c.post(
            "/settings/password", data={"new": "correct horse", "repeat": "other horse"}, follow_redirects=False
        )
        assert "error=" in bad.headers["location"]
        on = c.post("/settings/password", data={"new": "correct horse", "repeat": "correct horse"})
        assert on.status_code == 200 and token in on.text  # this browser stays signed in and sees the token
        assert "stevefax_session=" in on.request.headers["cookie"]
        with TestClient(create_app(tmp_path, start_loop=False)) as other:
            assert other.get("/settings", follow_redirects=False).headers["location"] == "/signin"
            assert other.post("/settings/name", data={"name": "Hacked"}).status_code == 401
            other.cookies.set("stevefax_session", "9999999999.forged")
            assert other.get("/settings", follow_redirects=False).status_code == 303
            assert other.get("/").status_code == 200 and other.get("/api/page/100").status_code == 200  # pages open
            assert other.post("/signin", data={"password": "wrong"}).status_code == 401
            assert other.post("/signin", data={"password": "correct horse"}).status_code == 200
            assert token in other.get("/settings").text
            for _ in range(5):
                other.post("/signin", data={"password": "wrong"})
            assert "Too many" in other.post("/signin", data={"password": "correct horse"}).text
        # a new password signs out every other browser; this one stays in
        c.post(
            "/settings/password", data={"current": "correct horse", "new": "battery staple", "repeat": "battery staple"}
        )
        assert c.get("/settings").status_code == 200
        assert c.post("/settings/signout").status_code == 200
        assert c.get("/settings", follow_redirects=False).status_code == 303
    # reset-password in the container turns sign-in off
    monkeypatch.setenv("STEVEFAX_DATA", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["stevefax", "reset-password"])
    app_module.main()
    with TestClient(create_app(tmp_path, start_loop=False)) as c:
        assert "No sign-in" in c.get("/settings").text


def test_https_choices(tmp_path: Path, monkeypatch) -> None:
    import ssl
    import sys

    from fastapi.testclient import TestClient

    from stevefax import app as app_module
    from stevefax.app import create_app
    from stevefax.tls import TLS

    t = TLS(tmp_path)
    assert t.start() == ("off", {}, "")
    assert t.configure("sideways", "", "", "") is not None
    assert "can't find" in (t.configure("own", "fullchain.pem", "privkey.pem", "") or "")
    assert t.configure("own", "../settings.json", "privkey.pem", "") is not None  # only files in the tls folder
    assert t.configure("self", "", "", "") is not None  # needs a name
    assert t.configure("self", "", "", "bad_name!") is not None
    assert t.configure("self", "", "", "stevefax.local, 192.168.1.20") is None
    mode, args, err = t.start()
    assert mode == "self" and not err
    ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(args["ssl_certfile"], args["ssl_keyfile"])
    first = (tmp_path / "tls" / "self-signed.pem").read_bytes()
    assert t.configure("self", "", "", "stevefax.local 192.168.1.20") is None
    assert (tmp_path / "tls" / "self-signed.pem").read_bytes() == first  # same names: same certificate
    # your own certificate: here, copies of the self-signed one
    (tmp_path / "tls" / "fullchain.pem").write_bytes(first)
    (tmp_path / "tls" / "privkey.pem").write_bytes((tmp_path / "tls" / "self-signed-key.pem").read_bytes())
    assert t.configure("own", "", "", "") is None and t.start()[0] == "own"
    (tmp_path / "tls" / "privkey.pem").write_text("broken")
    mode, args, err = t.start()
    assert mode == "off" and args == {} and "plain HTTP" in err  # a broken certificate falls back to HTTP
    assert t.configure("proxy", "", "", "") is None
    assert t.start() == ("proxy", {"proxy_headers": True, "forwarded_allow_ips": "*"}, "")
    with TestClient(create_app(tmp_path, start_loop=False, running=("off", err))) as c:
        page = c.get("/settings").text
        assert "Running now: Off" in page and "plain HTTP" in page and "Restart now" in page
        assert c.get("/certificate.pem").text.startswith("-----BEGIN CERTIFICATE-----")
        assert (
            "error="
            in c.post("/settings/https", data={"mode": "own", "cert": "nope.pem"}, follow_redirects=False).headers[
                "location"
            ]
        )
    monkeypatch.setenv("STEVEFAX_DATA", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["stevefax", "https-off"])
    app_module.main()
    assert t.start() == ("off", {}, "")


def test_horoscopes(tmp_path: Path) -> None:
    from datetime import date

    from stevefax.stars import SIGNS, reading

    day = date(2026, 12, 12)
    assert reading(0, day) == reading(0, day)  # the same all day
    assert len({reading(0, date(2026, 12, d)).text for d in range(1, 15)}) > 5  # and new most days
    page = Pages(Feeds(tmp_path)).stars(day)
    assert page["page"] == 470 and len(page["subpages"]) == len(SIGNS) == 12
    for sub in page["subpages"]:
        lines = ["".join(c["t"] for c in r["cells"]) for r in sub]
        assert all(len(s) == 40 for s in lines[1:]) and sum(2 if r.get("dh") else 1 for r in sub) <= 22
    lines = ["".join(c["t"] for c in r["cells"]) for r in page["subpages"][8]]
    assert "SAGITTARIUS" in lines[2] and "22 Nov to 21 Dec" in lines[3]
    assert validate("Stars", "https://example.com/rss", 450, []) is not None  # 451-479 would cover 470


def test_pop_charts(tmp_path: Path) -> None:
    import asyncio

    asked: list[httpx.URL] = []

    def handler(req: httpx.Request) -> httpx.Response:
        asked.append(req.url)
        m = req.url.params["method"]
        if req.url.params["api_key"] == "f" * 32:
            return httpx.Response(403, json={"error": 10, "message": "Invalid API key"})
        if m == "user.gettoptracks":
            tracks = [
                {"name": f"Song {i}", "playcount": str(20 - i), "artist": {"name": f"Band {i}"}} for i in range(12)
            ]
            return httpx.Response(200, json={"toptracks": {"track": tracks}})
        return httpx.Response(200, json={"topartists": {"artist": {"name": "Only Band", "playcount": "1"}}})

    feeds = Feeds(tmp_path, transport=httpx.MockTransport(handler))
    c = feeds.charts
    assert not c.on and "Connect Last.fm" in json.dumps(Pages(feeds).charts())
    assert c.configure("lastfm", "sam", "") is not None  # Last.fm needs a key
    assert c.configure("lastfm", "bad name!", "a" * 32) is not None
    assert c.configure("lastfm", "sam", "not-a-key") is not None

    async def go() -> None:
        async with httpx.AsyncClient(transport=feeds.transport) as client:
            await c.refresh(client, force=True)

    assert c.configure("lastfm", "sam", "f" * 32) is None
    asyncio.run(go())
    assert c.error == "ValueError: Invalid API key" and "f" * 32 not in c.error
    assert c.configure("librefm", "sam", "") is None  # Libre.fm: no key needed, and the old one is kept
    asyncio.run(go())
    assert not c.error and asked[-1].host == "libre.fm" and asked[-1].params["period"] == "7day"
    assert len(c.tracks) == 10 and c.artists[0].name == "Only Band"  # one artist comes back bare
    page = Pages(feeds).page(480)
    assert page is not None and len(page["subpages"]) >= 2
    lines = ["".join(cell["t"] for cell in r["cells"]) for sub in page["subpages"] for r in sub]
    assert all(len(s) == 40 for s in lines if not s.startswith(" TOP"))
    assert any(s.startswith("  1 Song 0") and s.endswith("20 plays ") for s in lines)
    assert any("1 play " in s for s in lines)
    feeds.set_switches({"charts": False})
    assert not c.on and Pages(feeds).page(480) is None
