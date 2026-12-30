"""The diary, jokes, home server and On This Day pages, the backup, and a screen's alarm."""

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from fastapi.testclient import TestClient
from test_home_servers import SECRET, lines, make, read

from stevefax.app import create_app
from stevefax.jokes import today
from stevefax.pages import DIARY, HISTORY, INDEX, JOKES, SERVER, Pages

CAL = "https://cal.test/private-s3cret-value/family.ics"


def text_of(page: dict[str, Any] | None) -> str:
    return "\n".join(row for sub in lines(page) for row in sub)


def calendar(day: date) -> str:
    return (
        "BEGIN:VCALENDAR\r\n"
        f"BEGIN:VEVENT\r\nUID:1\r\nDTSTART;VALUE=DATE:{day:%Y%m%d}\r\nSUMMARY:Bin day\r\nEND:VEVENT\r\n"
        f"BEGIN:VEVENT\r\nUID:2\r\nDTSTART:{day + timedelta(days=1):%Y%m%d}T183000\r\n"
        f"SUMMARY:{'A very long dentist appointment ' * 5}\r\nEND:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )


def test_diary(tmp_path: Path) -> None:
    status = 200
    body = calendar(date.today())
    feeds = make(tmp_path, lambda r: httpx.Response(status, text=body))
    pages = Pages(feeds)
    assert "settings page" in " ".join(text_of(pages.page(DIARY)).split())
    assert "DIARY" not in text_of(pages.page(INDEX)) and DIARY not in pages.tour()
    assert feeds.diary.configure(["ftp://x"]) and feeds.diary.configure([CAL] * 6)
    assert feeds.diary.configure([CAL.replace("https", "webcal")]) is None
    read(feeds, feeds.diary)
    got = text_of(pages.page(DIARY))
    assert "TODAY" in got and "All day  Bin day" in got and "TOMORROW" in got and "18:30" in got
    assert DIARY in pages.tour()
    # a calendar that stops answering keeps its last events, and nothing shows the address
    status = 404
    read(feeds, feeds.diary)
    got = text_of(pages.page(DIARY))
    assert "Bin day" in got and "calendar 1: HTTP 404" in got
    with TestClient(create_app(tmp_path, start_loop=False, feeds=feeds)) as c:
        shown = c.get("/settings").text
        assert "1 saved: leave empty to keep" in shown
        assert SECRET not in shown + got + c.get("/api/page/475").text + c.get("/settings/backup").text
        c.post("/settings/diary", data={"urls": ""}, follow_redirects=False)  # Save with nothing typed
        assert feeds.diary.urls == [CAL]
        evil = {"origin": "https://evil.test"}
        assert c.post("/settings/diary", data={"off": "1"}, headers=evil).status_code == 403
        c.post("/settings/diary", data={"off": "1"}, follow_redirects=False)
        assert feeds.diary.urls == []


def test_jokes_fit_every_day(tmp_path: Path) -> None:
    pages = Pages(make(tmp_path, lambda r: httpx.Response(404)))
    first = date(2027, 1, 1)
    for n in range(366):
        day = first + timedelta(days=n)
        page = pages.jokes(day)
        assert len(lines(page)) == 3
        assert today(day) == today(day)
        # what's hidden is the answers, and only those
        assert all(any(r.get("hide") for r in sub) and not sub[3].get("hide") for sub in page["subpages"])
    shown = pages.page(JOKES)
    assert shown and shown["reveal"]


ANSWERS: dict[str, Any] = {
    "{ array { state } }": {"array": {"state": "STARTED"}},
    "{ array { capacity { kilobytes { used total } } } }": {
        "array": {"capacity": {"kilobytes": {"used": "8000000000", "total": "16000000000"}}}
    },
    "{ info { os { hostname uptime } } }": {"info": {"os": {"hostname": "Tower", "uptime": "2026-01-01T00:00:00Z"}}},
    "disks": {
        "array": {
            "disks": [
                {"name": "disk1", "status": "DISK_OK", "temp": 34, "fsSize": "8000000000", "fsUsed": "4000000000"},
                {"name": "disk2", "status": "DISK_OK", "temp": None, "numErrors": "12", "fsSize": 8e9, "fsUsed": 4e9},
                {"name": "disk3", "status": "DISK_NP"},
            ]
        }
    },
    "docker": {
        "docker": {
            "containers": [{"names": [f"/app-{i:02}"], "state": "EXITED" if i == 7 else "RUNNING"} for i in range(40)]
        }
    },
}


def test_home_server(tmp_path: Path) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.headers["x-api-key"] == SECRET and req.url.path == "/graphql"
        q = json.loads(req.content)["query"]
        if "metrics" in q:
            return httpx.Response(400, json={"errors": [{"message": "Cannot query field"}]})  # an older version
        for key, answer in ANSWERS.items():
            if q == key or (key in ("disks", "docker") and f"{{ {key} {{" in q):
                return httpx.Response(200, json={"data": answer})
        return httpx.Response(200, json={"errors": [{"message": "no"}]})

    feeds = make(tmp_path, handler)
    pages = Pages(feeds)
    assert "Connect Unraid" in text_of(pages.page(SERVER))
    assert feeds.server.configure("http://tower.test/", SECRET) is None
    read(feeds, feeds.server)
    assert not feeds.server.error
    got = text_of(pages.page(SERVER))
    for want in (
        "Tower",
        "Started",
        "39 of 40 running",
        "Look at: disk2",
        "8.0 TB used of 16.0 TB (50%)",
        "asleep Errors",
    ):
        assert want in got, want
    assert "disk3" not in got and "asleep" in got and "Processor" not in got
    assert got.index("app-07") < got.index("app-00")  # what's stopped comes first
    assert "HOME SERVER" in text_of(pages.page(INDEX))


def test_on_this_day(tmp_path: Path) -> None:
    good = {"year": 1969, "text": "The first <i>tram</i> (pictured) runs in Testville."}
    ask: list[str] = []
    down = False

    def handler(req: httpx.Request) -> httpx.Response:
        ask.append(req.url.path)
        if down:
            return httpx.Response(503)
        kind = "selected" if "/selected/" in req.url.path else "events"
        extra = [{"year": 1900 + i, "text": f"Fact number {i} " + "and more " * 20} for i in range(30)]
        items = [good, {"year": 1914, "text": "The Battle of Test begins."}] if kind == "selected" else extra
        return httpx.Response(200, json={kind: items})

    feeds = make(tmp_path, handler)
    pages = Pages(feeds)
    assert "arrives within" in text_of(pages.page(HISTORY))
    import asyncio

    async def go(day: date) -> None:
        async with httpx.AsyncClient(transport=feeds.transport) as client:
            await feeds.history.refresh(client, day)

    asyncio.run(go(date.today()))
    got = text_of(pages.page(HISTORY))
    assert "1969" in got and "tram runs in" in " ".join(got.split()) and "Battle" not in got and "Wikipedia" in got
    assert len(feeds.history.events) == 10 and len(ask) == 2
    asyncio.run(go(date.today()))
    assert len(ask) == 2  # once a day
    down = True
    asyncio.run(go(date.today() + timedelta(days=1)))
    assert feeds.history.error == "HTTP 503" and "tram" in text_of(pages.page(HISTORY))


def test_backup_and_restore(tmp_path: Path) -> None:
    old = make(tmp_path / "old", lambda r: httpx.Response(200, json={}))
    old.feeds = []
    old.add("News", "https://example.test/rss", 150)
    old.weather.set_place({"name": "Leeds", "lat": 53.8, "lon": -1.55})
    old.brand.set_name("ourfax")
    old.set_switches({k: k != "quiz" for k in old.switches} | {"quiz": False})
    old.server.configure("http://tower.test", SECRET)
    old.mealie.configure("http://mealie.test", SECRET)
    old.diary.configure([CAL])
    old.screens.check_in("kitchen", False)
    old.screens.set("kitchen", False, True, {"alarm": "07:15", "alarm_days": "weekdays", "style": "jazz"})
    with TestClient(create_app(tmp_path / "old", start_loop=False, feeds=old)) as c:
        r = c.get("/settings/backup")
        assert "attachment" in r.headers["content-disposition"] and SECRET not in r.text
        saved = r.content

    new = make(tmp_path / "new", lambda r: httpx.Response(200, json={}))
    new.server.configure("http://elsewhere.test", "other-token")
    with TestClient(create_app(tmp_path / "new", start_loop=False, feeds=new)) as c:

        def restore(data: bytes, **kw: Any) -> str:
            r = c.post("/settings/restore", files={"file": ("b.json", data)}, follow_redirects=False, **kw)
            return r.headers.get("location", str(r.status_code))

        before = (tmp_path / "new" / "settings.json").read_text()
        assert restore(saved, headers={"origin": "https://evil.test"}) == "403"
        b = json.loads(saved)
        bad = [b"{", b"[]", b"[" * 100_000, json.dumps(b | {"feeds": [{"name": "x"}]}).encode(),
               json.dumps(b | {"feeds": [{"name": "x", "url": "file:///etc/passwd", "page": 150}]}).encode(),
               json.dumps(b | {"weather": 3}).encode()]  # fmt: skip
        assert all("error=" in restore(x) for x in bad)
        assert (tmp_path / "new" / "settings.json").read_text() == before
        where = restore(saved)
        assert "note=" in where and "Unraid" in where and "Diary" in where
        assert "Your backup is back." in c.get(where).text
    assert [(f.name, f.page) for f in new.feeds] == [("News", 150)]
    assert new.weather.place == old.weather.place and new.brand.name == "ourfax" and not new.switches["quiz"]
    assert new.screens.screens["kitchen"] == old.screens.screens["kitchen"]
    # a token saved for one address never goes to the address a backup names
    assert (new.server.url, new.server.token) == ("http://tower.test", "")


def test_screen_alarm(tmp_path: Path) -> None:
    feeds = make(tmp_path, lambda r: httpx.Response(404))
    with TestClient(create_app(tmp_path, start_loop=False, feeds=feeds)) as c:
        c.get("/api/screen?name=bedroom")
        form = {"name": "bedroom", "remote": "1", "controls": "1", "alarm": "06:45", "alarm_days": "weekends"}
        c.post("/settings/screen", data=form)
        got = c.get("/api/screen?name=bedroom").json()
        assert (got["alarm"], got["alarm_days"]) == ("06:45", "weekends")
        assert "value='06:45'" in c.get("/settings").text
        for bad in ("25:00", "6:45", "<b>", ""):
            c.post("/settings/screen", data=form | {"alarm": bad})
            assert "alarm" not in c.get("/api/screen?name=bedroom").json()


def test_finished_events_leave_today(tmp_path: Path) -> None:
    feeds = make(tmp_path, lambda r: httpx.Response(200))
    now = datetime(2027, 5, 1, 12, 0).astimezone()
    hour = timedelta(hours=1)
    feeds.diary.found = {
        "x": [(now - 3 * hour, now - 2 * hour, False, "Gone"), (now - hour, now + hour, False, "On now")]
    }
    assert [[e[3] for e in events] for _, events in feeds.diary.days(now)] == [["On now"]]
