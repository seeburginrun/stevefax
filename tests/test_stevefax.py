import json
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from stevefax.app import create_app
from stevefax.feeds import Feed, Feeds, clean, parse, validate
from stevefax.pages import ROWS, Pages, W, height

RSS = (
    b"""<?xml version="1.0"?><rss version="2.0"><channel><title>Test</title>
<item><title>Storm closes &lt;b&gt;bridges&lt;/b&gt; &amp; roads</title>
<description><![CDATA[<p>High winds shut the coast road \xe2\x80\x98for hours\xe2\x80\x99.</p>]]></description>
<link>https://example.test/1</link><pubDate>Fri, 11 Dec 2026 14:05:00 GMT</pubDate></item>
<item><title>Second story</title><description>"""
    + b"Word " * 300
    + b"""</description></item>
</channel></rss>"""
)


def feeds_with(tmp: Path, handler=None) -> Feeds:
    return Feeds(tmp, transport=httpx.MockTransport(handler or (lambda r: httpx.Response(200, content=RSS))))


def test_parse_cleans_feed_text() -> None:
    stories = parse(RSS)
    assert [s.title for s in stories] == ["Storm closes bridges & roads", "Second story"]
    assert stories[0].summary == "High winds shut the coast road 'for hours'."
    assert stories[0].published.startswith("2026-12-11T14:05")
    assert clean("a&nbsp;&nbsp;b <br/> c") == "a b c"


def test_validate_keeps_feeds_apart() -> None:
    news = [Feed("News", "https://x.test/rss", 101)]
    assert validate("Biz", "https://x.test/rss", 201, news) is None
    assert "http" in (validate("Biz", "ftp://x.test", 201, news) or "")
    assert "101 to 899" in (validate("Biz", "https://x.test", 100, news) or "")
    assert "too close" in (validate("Biz", "https://x.test", 120, news) or "")


async def test_pages_from_fetched_feeds(tmp_path: Path) -> None:
    feeds = feeds_with(tmp_path)
    await feeds.refresh()
    pages = Pages(feeds)
    assert 100 in pages.numbers() and 101 in pages.numbers() and 102 in pages.numbers()
    story = pages.page(102)
    assert story and story["link"] == "https://example.test/1"
    assert story["fastext"][0] == ("Next", 103) and story["fastext"][3] == ("Index", 100)
    long = pages.page(103)
    assert long and len(long["subpages"]) > 1  # 300 words don't fit one screen
    for sub in long["subpages"] + story["subpages"] + pages.page(100)["subpages"]:
        assert height(sub) <= ROWS
        for row in sub:
            assert sum(len(c["t"]) for c in row["cells"]) == W
    assert pages.page(104) is None
    assert pages.step(103, 1) == 140 and pages.step(100, -1) == max(pages.numbers())
    # the cache survives a restart
    assert Feeds(tmp_path).feeds[0].stories[0].title == "Storm closes bridges & roads"


async def test_failed_fetch_keeps_old_stories(tmp_path: Path) -> None:
    feeds = feeds_with(tmp_path)
    await feeds.refresh()
    feeds.transport = httpx.MockTransport(lambda r: httpx.Response(503))
    await feeds.refresh()
    assert feeds.feeds[0].stories and "503" in feeds.feeds[0].error
    assert "Out of date" not in json.dumps(Pages(feeds).page(101))  # one miss isn't news
    feeds.feeds[0].fetched = "2026-12-11T14:05:00+00:00"
    for n in (100, 101, 102):  # the index's top stories, the section and a story
        for sub in Pages(feeds).page(n)["subpages"]:
            line = next(r for r in sub if "Out of date" in r["cells"][0]["t"])
            assert line["cells"][0]["fg"] == "r" and line["cells"][0]["t"].rstrip().endswith("11 Dec")
            assert height(sub) <= ROWS
            break


def test_app_pages_and_settings(tmp_path: Path) -> None:
    feeds = feeds_with(tmp_path)
    with TestClient(create_app(tmp_path, start_loop=False, feeds=feeds)) as c:
        assert c.get("/").status_code == 200
        assert c.get("/api/page/100").json()["page"] == 100
        assert c.get("/api/page/555").status_code == 404
        assert c.get("/api/page/100?step=1").json()["page"] == 101
        r = c.post(
            "/settings/add", data={"name": "Biz", "url": "https://x.test/rss", "page": "201"}, follow_redirects=False
        )
        assert r.status_code == 303 and any(f.page == 201 for f in feeds.feeds)
        assert "Biz" in c.get("/settings").text
        bad = c.post(
            "/settings/add", data={"name": "X", "url": "https://x.test", "page": "205"}, follow_redirects=False
        )
        assert "too%20close" in bad.headers["location"]
        evil = c.post("/settings/remove", data={"page": "201"}, headers={"Origin": "https://evil.test"})
        assert evil.status_code == 403 and any(f.page == 201 for f in feeds.feeds)
        c.post("/settings/remove", data={"page": "201"})
        assert not any(f.page == 201 for f in feeds.feeds)
        assert "<script" not in c.get("/settings?error=<script>").text


def test_parse_drops_links_that_are_not_web_addresses() -> None:
    body = RSS.replace(b"https://example.test/1", b"javascript:alert(1)")
    assert parse(body)[0].link == ""
    assert parse(RSS)[0].link == "https://example.test/1"


def test_damaged_settings_are_set_aside_and_others_kept(tmp_path: Path) -> None:
    from stevefax import settings

    f = tmp_path / "settings.json"
    f.write_text("{ half a fi", encoding="utf-8")
    assert settings.read(f) == {}
    assert (tmp_path / "settings.json.bad").read_text(encoding="utf-8") == "{ half a fi"
    settings.update(f, tv={"country": "GB"})
    settings.update(f, plex={"url": ""})
    assert settings.read(f) == {"tv": {"country": "GB"}, "plex": {"url": ""}}
    assert not (tmp_path / "settings.json.tmp").exists()
    f.write_text("{ broken", encoding="utf-8")
    Feeds(tmp_path)  # starts with defaults instead of failing
