"""The web app: the teletext screen, its page API and the feeds settings page."""

import asyncio
import contextlib
import html
import os
import secrets
import time
from collections.abc import AsyncIterator
from importlib.metadata import version
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx
from fastapi import FastAPI, Form, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from stevefax.feeds import SWITCHES, Feeds
from stevefax.pages import INDEX, Pages, when
from stevefax.screens import OPTIONS

STATIC = Path(__file__).parent / "static"


def create_app(data: Path, *, start_loop: bool = True, feeds: Feeds | None = None) -> FastAPI:
    feeds = feeds or Feeds(data)
    pages = Pages(feeds)

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        loops = [feeds.loop(), feeds.home.loop(feeds.transport), feeds.plex.loop(feeds.transport)] if start_loop else []
        tasks = [asyncio.create_task(c) for c in loops]
        yield
        for task in tasks:
            task.cancel()

    app = FastAPI(title="stevefax", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.feeds = feeds
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    def same_origin(request: Request) -> bool:
        """Form posts only from this site's own pages (no sign-in: keep it on your LAN)."""
        origin = request.headers.get("origin") or request.headers.get("referer") or ""
        return not origin or urlsplit(origin).netloc == request.headers.get("host")

    @app.get("/")
    async def screen() -> FileResponse:
        return FileResponse(STATIC / "index.html")

    @app.get("/api/page/{n}")
    async def page(n: int, step: int = 0) -> JSONResponse:
        if step:
            n = pages.step(n, 1 if step > 0 else -1)
        p = pages.page(n)
        if p is None:
            return JSONResponse({"page": n, "error": "not found"}, status_code=404)
        return JSONResponse(p, headers={"Cache-Control": "no-store"})

    @app.get("/settings", response_class=HTMLResponse)
    async def settings(request: Request, error: str = "") -> str:
        rows = "".join(
            f"<tr><td>{f.page}</td><td>{html.escape(f.name)}</td>"
            f"<td class=url>{html.escape(f.url)}</td>"
            f"<td>{len(f.stories)} stories"
            + (f"<br><span class=err>{html.escape(f.error)}</span>" if f.error else "")
            + f"</td><td><form method=post action=/settings/remove><input type=hidden name=page value={f.page}>"
            f"<button>Remove</button></form></td></tr>"
            for f in feeds.feeds
        )
        err = f"<p class=err role=alert>{html.escape(error)}</p>" if error else ""
        town = (feeds.weather.place or {}).get("name", "")
        tv = feeds.tv.settings()
        ha = feeds.home.settings()

        def tick(on: bool) -> str:
            return " checked" if on else ""

        screen_rows = "".join(
            f"<tr><td>{html.escape(name)}</td><td>{html.escape(when(feeds.screens.seen.get(name, '')))}</td>"
            f"<td colspan=2><form method=post action=/settings/screen class=inline>"
            f"<input type=hidden name=name value={html.escape(name)}>"
            f"<label><input type=checkbox name=remote value=1{tick(s['remote'])}> Remote control</label> "
            f"<label><input type=checkbox name=controls value=1{tick(s['controls'])}> Other buttons</label> "
            + "".join(
                f"<label>{label} <select name={k}><option value=''>Screen's choice</option>"
                + "".join(f"<option{' selected' if s.get(k) == v else ''}>{v}</option>" for v in OPTIONS[k])
                + "</select></label> "
                for k, label in (
                    ("crt", "CRT"),
                    ("shape", "Shape"),
                    ("tv", "TV mode"),
                    ("music", "Music"),
                    ("style", "Style"),
                )  # fmt: skip
            )
            + "<button>Save</button> <button name=forget value=1>Forget</button></form></td></tr>"
            for name, s in sorted(feeds.screens.screens.items())
        )
        page_labels = {"weather": "Weather (400)", "tv": "TV listings (600 to 629)", "quiz": "Fastext Quiz (700)",
                       "home": "Home Assistant (800)", "now": "Now Playing (850)"}  # fmt: skip
        page_ticks = "".join(
            f"<label class=check><input type=checkbox name=on value={k}{tick(feeds.page_on(k))}>"
            f" {page_labels[k]}</label>"
            for k in SWITCHES
        )
        host = html.escape(request.headers.get("host", "stevefax:8750"))
        return f"""<!doctype html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width, initial-scale=1"><title>stevefax settings</title>
<meta name=description content="Settings for stevefax: feeds, screens, weather, TV listings, Home Assistant and Plex.">
<link rel=icon href=/static/favicon.svg type=image/svg+xml>
<link rel=stylesheet href=/static/settings.css></head><body><div class=wrap>
<header><h1>stevefax settings</h1><p><a href=/>Back to the pages</a></p>
<p class=hint>stevefax is free software under the AGPL-3.0: get the
<a href=https://github.com/seeburginrun/stevefax>source code</a>.</p>
<p class=warn role=note><strong>No sign-in.</strong> Anyone who can open stevefax can change these settings and
read the newsflash token. Keep it on your own network and don't open it to the internet.</p>{err}</header>
<nav class=toc aria-label="Settings sections"><ul>
<li><a href=#feeds>Feeds</a></li><li><a href=#pages>Pages</a></li><li><a href=#screens>Screens</a></li>
<li><a href=#weather>Weather</a></li>
<li><a href=#tv>TV listings</a></li><li><a href=#home-assistant>Home Assistant</a></li>
<li><a href=#plex>Plex</a></li><li><a href=#newsflash>Newsflash</a></li></ul></nav>
<main>
<section id=feeds><h2>Feeds</h2>
<table><thead><tr><th>Page</th><th>Name</th><th>Address</th><th>Stories</th><th></th></tr></thead>
<tbody>{rows}</tbody></table>
<h3>Add a feed</h3>
<form method=post action=/settings/add class=add>
<label>Name <input name=name maxlength=20 required placeholder=Business></label>
<label>RSS address <input name=url type=url required placeholder=https://feeds.bbci.co.uk/news/business/rss.xml></label>
<label>Page <input name=page type=number min=101 max=899 required placeholder=201></label>
<button>Add</button></form>
<p class=hint>Each feed uses its page for the headlines and the 29 pages after it for its stories,
so leave 30 pages between feeds. stevefax fetches feeds every 5 minutes.</p>
<form method=post action=/settings/refresh><button>Fetch all feeds now</button></form>
</section>
<section id=pages><h2>Pages</h2>
<form method=post action=/settings/pages class=add>
{page_ticks}
<button>Save</button></form>
<p class=hint>A page that's off disappears from the index, the Fastext keys and TV mode, and its
number shows nothing. Home Assistant and Plex also stop being asked while their page is off.</p>
</section>
<section id=screens><h2>Screens</h2>
<p class=hint>Name a screen in its address, such as <code>/?screen=kitchen</code>. Browsers without
a name share "default". Each screen has two switches: the remote, and the other buttons. With both
switches off, the screen fills its display (kiosk mode). A screen picks up changes within 5
seconds. You can also fix a screen's CRT, shape, TV mode, music and style, or leave them to the
screen's own buttons. <code>&amp;kiosk=1</code> starts a new screen with both switches off. For
music on a screen nobody touches, start its browser with
<code>--autoplay-policy=no-user-gesture-required</code>. This page stays at
<code>/settings</code> whatever a screen shows.</p>
<table class=screens><thead><tr><th>Screen</th><th>Last seen</th><th colspan=2>Shows</th></tr></thead>
<tbody>{screen_rows or "<tr><td colspan=4>No screens have checked in.</td></tr>"}</tbody></table>
</section>
<section id=weather><h2>Weather</h2><p class=where>Page 400</p>
<form method=post action=/settings/weather class=add>
<label>Town for page 400 <input name=town maxlength=60 value="{html.escape(town)}" placeholder=Leeds></label>
<button>Save</button></form>
<p class=hint>stevefax keeps only the town and its rough position, in settings.json on this server.
Leave it empty to turn the weather off.</p>
</section>
<section id=tv><h2>TV listings</h2><p class=where>Pages 600 to 629</p>
<form method=post action=/settings/tv class=add>
<label>Country (two letters)
<input name=country maxlength=2 value="{html.escape(tv["country"])}" placeholder=GB></label>
<label>Channels, one per line, in order (up to 20)
<textarea name=channels rows=10>{html.escape(chr(10).join(tv["channels"]))}</textarea></label>
<button>Save</button></form>
<p class=hint>Enter channel names as the guide spells them. For your region's BBC One, for
example, enter BBC One Yorks HD or BBC One ScotHD. Leave the country empty to turn TV listings off.</p>
<details><summary>Every channel in the guide ({len(tv["names"])})</summary>
<p class=hint>{html.escape(", ".join(tv["names"]))}</p></details>
</section>
<section id=home-assistant><h2>Home Assistant</h2><p class=where>Page 800</p>
<form method=post action=/settings/ha class=add>
<label>Address <input name=url type=url value="{html.escape(ha["url"])}" placeholder=http://192.168.1.10:8123></label>
<label>Long-lived access token <input name=token type=password autocomplete=off
placeholder="{"Saved: leave empty to keep it" if ha["token_set"] else "From your HA profile, Security tab"}"></label>
<label>Entities, one per line, in order (up to 40)
<textarea name=entities rows=8 placeholder=sensor.living_room_temperature>
{html.escape(chr(10).join(ha["entities"]))}</textarea></label>
<button>Save</button></form>
<p class=hint>The token stays in settings.json on this server; pages only show the states. Make
it on a Home Assistant user that isn't an administrator. Leave the address empty to turn it off.
{f"<br><span class=err>{html.escape(feeds.home.error)}</span>" if feeds.home.error else ""}</p>
</section>
<section id=plex><h2>Plex</h2><p class=where>Page 850</p>
<form method=post action=/settings/plex class=add>
<label>Address <input name=url type=url value="{html.escape(feeds.plex.url)}" placeholder=https://192-168-1-20.&lt;id&gt;.plex.direct:32400></label>
<label>Token <input name=token type=password autocomplete=off
placeholder="{"Saved: leave empty to keep it" if feeds.plex.token else "Your Plex token (X-Plex-Token)"}"></label>
<label class=check><input type=checkbox name=announce value=1{" checked" if feeds.plex.announce else ""}>
A newsflash on every screen when something starts playing</label>
<button>Save</button></form>
<p class=hint>If Plex requires secure connections, use its plex.direct address (the one Plex Web
uses on your network): a bare IP address fails Plex's certificate check. Page 850 shows what's
playing, with each poster in block graphics. The token stays in
settings.json on this server. Leave the address empty to turn it off.
{f"<br><span class=err>{html.escape(feeds.plex.error)}</span>" if feeds.plex.error else ""}</p>
</section>
<section id=newsflash><h2>Newsflash</h2>
<p class=hint>Home Assistant (or anything else) can put a flashing message on every screen:
<code>POST http://{host}/api/flash</code> with the header
<code>Authorization: Bearer {html.escape(feeds.home.flash_token)}</code> and a body such as
<code>{{"title": "Doorbell", "text": "Someone is at the front door", "seconds": 30}}</code>.
An empty text clears it.</p>
</section>
</main></div></body></html>"""

    @app.post("/settings/add")
    async def add(request: Request, name: str = Form(), url: str = Form(), page: int = Form()):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        if err := feeds.add(name, url, page):
            return RedirectResponse(f"/settings?error={quote(err)}", status_code=303)
        await feeds.refresh()
        return RedirectResponse("/settings#feeds", status_code=303)

    @app.post("/settings/pages")
    async def pages_settings(request: Request):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        ticked = set((await request.form()).getlist("on"))
        feeds.set_switches({name: name in ticked for name in SWITCHES})
        return RedirectResponse("/settings#pages", status_code=303)

    @app.post("/settings/remove")
    async def remove(request: Request, page: int = Form()):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        feeds.remove(page)
        return RedirectResponse("/settings#feeds", status_code=303)

    @app.post("/settings/refresh")
    async def refresh(request: Request):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        await feeds.refresh()
        return RedirectResponse("/settings#feeds", status_code=303)

    @app.post("/settings/weather")
    async def weather(request: Request, town: str = Form("")):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        async with httpx.AsyncClient(timeout=15, transport=feeds.transport) as client:
            if err := await feeds.weather.set_town(client, town[:60]):
                return RedirectResponse(f"/settings?error={quote(err)}", status_code=303)
            await feeds.weather.refresh(client)
        return RedirectResponse("/settings#weather", status_code=303)

    @app.post("/settings/tv")
    async def tv_settings(request: Request, country: str = Form(""), channels: str = Form("")):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        if err := feeds.tv.configure(country, channels.splitlines()):
            return RedirectResponse(f"/settings?error={quote(err)}", status_code=303)
        async with httpx.AsyncClient(timeout=120, transport=feeds.transport, follow_redirects=True) as client:
            await feeds.tv.refresh(client, force=True)
        return RedirectResponse("/settings#tv", status_code=303)

    @app.post("/settings/ha")
    async def ha_settings(request: Request, url: str = Form(""), token: str = Form(""), entities: str = Form("")):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        if err := feeds.home.configure(url, token, entities.splitlines()):
            return RedirectResponse(f"/settings?error={quote(err)}", status_code=303)
        async with httpx.AsyncClient(timeout=10, transport=feeds.transport) as client:
            await feeds.home.refresh(client)
        return RedirectResponse("/settings#home-assistant", status_code=303)

    @app.post("/settings/screen")
    async def screen_settings(
        request: Request, name: str = Form(), remote: str = Form(""), controls: str = Form(""), forget: str = Form("")
    ):
        form = await request.form()
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        if forget:
            feeds.screens.forget(name)
        else:
            feeds.screens.set(name, remote == "1", controls == "1", {k: str(form.get(k, "")) for k in OPTIONS})
        return RedirectResponse("/settings#screens", status_code=303)

    @app.get("/api/screen")
    async def screen_check(name: str = "default", kiosk: int = 0) -> JSONResponse:
        return JSONResponse(feeds.screens.check_in(name, bool(kiosk)), headers={"Cache-Control": "no-store"})

    @app.post("/settings/plex")
    async def plex_settings(request: Request, url: str = Form(""), token: str = Form(""), announce: str = Form("")):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        if err := feeds.plex.configure(url, token, announce == "1"):
            return RedirectResponse(f"/settings?error={quote(err)}", status_code=303)
        async with httpx.AsyncClient(timeout=10, transport=feeds.transport) as client:
            await feeds.plex.refresh(client)
        return RedirectResponse("/settings#plex", status_code=303)

    @app.post("/api/flash")
    async def post_flash(request: Request) -> JSONResponse:
        auth = request.headers.get("authorization", "")
        if not secrets.compare_digest(auth.encode(), f"Bearer {feeds.home.flash_token}".encode()):
            return JSONResponse({"error": "wrong or missing token"}, status_code=401)
        try:
            body = await request.json()
            text_ = str(body.get("text", "")).strip()[:240]
            title = str(body.get("title") or "Newsflash").strip()[:30]
            seconds = min(max(int(body.get("seconds", 30)), 5), 3600)
        except (ValueError, TypeError, AttributeError):
            return JSONResponse({"error": "send JSON: text, and optionally title and seconds"}, status_code=400)
        feeds.set_flash(title, text_, seconds)
        return JSONResponse({"ok": True})

    @app.get("/api/flash")
    async def get_flash() -> JSONResponse:
        flash = feeds.flash
        live = flash if flash and flash["until"] > time.time() else {}
        return JSONResponse({k: v for k, v in live.items() if k != "until"}, headers={"Cache-Control": "no-store"})

    @app.get("/api/quiz")
    async def quiz() -> JSONResponse:
        return JSONResponse({"questions": feeds.quiz.round()}, headers={"Cache-Control": "no-store"})

    @app.get("/api/tour")
    async def tour() -> list[int]:
        return pages.tour()

    @app.get("/healthz")
    async def healthz() -> dict[str, object]:
        return {"ok": True, "version": version("stevefax"), "feeds": len(feeds.feeds), "index": INDEX}

    return app


def main() -> None:
    import uvicorn

    data = Path(os.environ.get("STEVEFAX_DATA", "data"))
    uvicorn.run(
        create_app(data),
        host=os.environ.get("STEVEFAX_HOST", "0.0.0.0"),
        port=int(os.environ.get("STEVEFAX_PORT", "8750")),
    )
