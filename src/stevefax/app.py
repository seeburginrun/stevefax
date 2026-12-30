"""The web app: the teletext screen, its page API and the feeds settings page."""

import asyncio
import contextlib
import html
import json
import os
import secrets
import signal
import time
from collections.abc import AsyncIterator
from importlib.metadata import version
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx
from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from stevefax import backup
from stevefax.adblock import SERVICES as ADBLOCK_SERVICES
from stevefax.auth import COOKIE, SESSION_S, Auth
from stevefax.brand import MAX_UPLOAD
from stevefax.charts import SERVICES as CHART_SERVICES
from stevefax.feeds import SWITCHES, Feeds
from stevefax.pages import INDEX, Pages, when
from stevefax.screens import OPTIONS
from stevefax.source import Source
from stevefax.tls import MODES, TLS

STATIC = Path(__file__).parent / "static"


def create_app(
    data: Path, *, start_loop: bool = True, feeds: Feeds | None = None, running: tuple[str, str] = ("off", "")
) -> FastAPI:
    """``running``: the HTTPS mode stevefax started with, and why it fell back to HTTP if it did."""
    feeds = feeds or Feeds(data)
    pages = Pages(feeds)
    auth = Auth(data)
    tls = TLS(data)

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        tasks = []
        if start_loop:
            loops = [feeds.loop(), *(x.loop(feeds.transport) for x in (feeds.home, feeds.plex, feeds.jellyfin))]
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

    def with_brand(page: str) -> str:
        """A page with the household's name in its title and its own picture as the tab icon."""
        page = page.replace("<title>stevefax", f"<title>{html.escape(feeds.brand.name)}")
        if feeds.brand.has_icon:
            v = int(feeds.brand.icon_file.stat().st_mtime)  # a new picture gets a new address, past caches
            page = page.replace('"/static/favicon.svg" type="image/svg+xml"', f'"/icon.png?v={v}" type="image/png"')
            page = page.replace('"/static/icon.png"', f'"/icon.png?v={v}"')
        return page

    @app.middleware("http")
    async def sign_in_first(request: Request, call_next):  # type: ignore[no-untyped-def]
        """With sign-in on, /settings and everything under it needs a signed-in browser."""
        path = request.url.path
        if (path == "/settings" or path.startswith("/settings/")) and auth.on:
            if not auth.valid(request.cookies.get(COOKIE, "")):
                if request.method == "GET":
                    return RedirectResponse("/signin", status_code=303)
                return JSONResponse({"error": "sign in first"}, status_code=401)
        return await call_next(request)

    def signin_page(error: str = "") -> str:
        err = f"<p class=err role=alert>{html.escape(error)}</p>" if error else ""
        return with_brand(f"""<!doctype html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width, initial-scale=1"><title>stevefax sign-in</title>
<link rel=icon href="/static/favicon.svg" type="image/svg+xml">
<link rel=stylesheet href=/static/settings.css></head><body><div class="wrap one">
<header><h1>Sign in to {html.escape(feeds.brand.name)} settings</h1><p><a href=/>Back to the pages</a></p>{err}</header>
<main><section><form method=post action=/signin class=add>
<label>Password <input name=password type=password autocomplete=current-password required autofocus></label>
<button>Sign in</button></form>
<p class=hint>Forgotten it? On the server, run
<code>docker exec stevefax stevefax reset-password</code> to turn sign-in off, then set a new one.</p>
</section></main></div></body></html>""")

    @app.get("/signin", response_class=HTMLResponse)
    async def signin_form() -> str:
        return signin_page()

    @app.post("/signin")
    async def signin(request: Request, password: str = Form("")):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        if not auth.on:
            return RedirectResponse("/settings", status_code=303)
        if err := auth.check(password):
            return HTMLResponse(signin_page(err), status_code=401)
        return signed_in(RedirectResponse("/settings", status_code=303), request)

    def signed_in(response: RedirectResponse, request: Request) -> RedirectResponse:
        response.set_cookie(COOKIE, auth.session(), max_age=SESSION_S, httponly=True, samesite="strict",
                            secure=request.url.scheme == "https")  # fmt: skip
        return response

    @app.post("/settings/signout")
    async def signout(request: Request):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        response = RedirectResponse("/", status_code=303)
        response.delete_cookie(COOKIE)
        return response

    @app.post("/settings/password")
    async def password_settings(
        request: Request, current: str = Form(""), new: str = Form(""), repeat: str = Form(""), off: str = Form("")
    ):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        if auth.on and (err := auth.check(current)):
            return RedirectResponse(f"/settings?error={quote(err)}#sign-in", status_code=303)
        if off:
            auth.clear()
            return RedirectResponse("/settings#sign-in", status_code=303)
        if err := auth.set_password(new, repeat):
            return RedirectResponse(f"/settings?error={quote(err)}#sign-in", status_code=303)
        return signed_in(RedirectResponse("/settings#sign-in", status_code=303), request)  # this browser stays in

    @app.get("/", response_class=HTMLResponse)
    async def screen() -> str:
        return with_brand((STATIC / "index.html").read_text(encoding="utf-8"))

    @app.get("/manifest.webmanifest")
    async def manifest() -> JSONResponse:
        """What a browser needs to install stevefax as an app: its name, icon and a window of its own."""
        icon = "/static/icon.png"
        if feeds.brand.has_icon:
            icon = f"/icon.png?v={int(feeds.brand.icon_file.stat().st_mtime)}"
        name = feeds.brand.name
        body = {
            "name": name,
            "short_name": name,
            "description": "Teletext pages from your feeds and your home.",
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "background_color": "#000000",
            "theme_color": "#000000",
            "icons": [{"src": icon, "sizes": "512x512", "type": "image/png"}],
        }
        return JSONResponse(body, media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})

    @app.get("/icon.png")
    async def icon() -> FileResponse:
        if feeds.brand.has_icon:
            return FileResponse(feeds.brand.icon_file, media_type="image/png")
        return FileResponse(STATIC / "icon.png", media_type="image/png")

    @app.get("/api/page/{n}")
    async def page(n: int, step: int = 0) -> JSONResponse:
        if step:
            n = pages.step(n, 1 if step > 0 else -1)
        p = pages.page(n)
        if p is None:
            return JSONResponse({"page": n, "error": "not found"}, status_code=404)
        return JSONResponse(p, headers={"Cache-Control": "no-store"})

    @app.get("/settings", response_class=HTMLResponse)
    async def settings(request: Request, error: str = "", note: str = "") -> str:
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
        err += f"<p class=note role=status>{html.escape(note)}</p>" if note else ""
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
                    ("alarm_days", "Alarm days"),
                )  # fmt: skip
            )
            + f"<label>Alarm <input type=time name=alarm value='{html.escape(s.get('alarm', ''))}'></label> "
            + "<button>Save</button> <button name=forget value=1>Forget</button></form></td></tr>"
            for name, s in sorted(feeds.screens.screens.items())
        )
        page_labels = {"weather": "Weather (400)", "stars": "Horoscopes (470)", "games": "Games (471)",
                       "recipes": "Recipes (472)", "broadband": "Broadband (473)",
                       "adblock": "Ad Blocking (474)", "diary": "Diary (475)",
                       "jokes": "Jokes and riddles (476)", "server": "Home Server (477)",
                       "history": "On This Day (478)", "charts": "Pop Charts (480)",
                       "tv": "TV listings (600 to 629)", "quiz": "Fastext Quiz (700)",
                       "home": "Home Assistant (800)", "now": "Now Playing (850)"}  # fmt: skip
        page_ticks = "".join(
            f"<label class=check><input type=checkbox name=on value={k}{tick(feeds.page_on(k))}>"
            f" {page_labels[k]}</label>"
            for k in SWITCHES
        )
        host = html.escape(request.headers.get("host", "stevefax:8750"))
        back_to_steve = "<form method=post action=/settings/icon/clear><button>Go back to Steve</button></form>"
        back_to_steve = back_to_steve if feeds.brand.has_icon else ""
        charts_options = "".join(
            f"<option value={k}{' selected' if feeds.charts.service == k else ''}>{label}</option>"
            for k, (label, _) in CHART_SERVICES.items()
        )
        adblock_options = "".join(
            f"<option value={k}{' selected' if feeds.adblock.service == k else ''}>{label}</option>"
            for k, label in ADBLOCK_SERVICES.items()
        )

        n = len(feeds.diary.urls)
        diary_saved = f"{n} saved: leave empty to keep" if n else "https://calendar.example.com/family.ics"

        def kept(secret: str, source: Source) -> str:
            failed = f"<br><span class=err>{html.escape(source.error)}</span>" if source.error else ""
            return (
                f"The {secret} stays in settings.json on this server. Leave the address empty to turn it off.{failed}"
            )

        if auth.on:
            warning = """<p class=warn role=note><strong>Signed in.</strong> The pages and the remote stay open
to anyone on your network; only these settings need the password. stevefax sends it over plain HTTP,
so keep stevefax on your own network and don't open it to the internet.</p>"""
            token = f"""<details><summary>Show the token</summary>
<p><code>{html.escape(feeds.home.flash_token)}</code></p></details>"""
            sign_in = """<form method=post action=/settings/password class=add>
<label>Current password <input name=current type=password autocomplete=current-password required></label>
<label>New password <input name=new type=password autocomplete=new-password minlength=8 required></label>
<label>New password again <input name=repeat type=password autocomplete=new-password minlength=8 required></label>
<button>Change password</button></form>
<form method=post action=/settings/password class=add>
<label>Current password <input name=current type=password autocomplete=current-password required></label>
<button name=off value=1>Turn sign-in off</button></form>
<form method=post action=/settings/signout><button>Sign out</button></form>
<p class=hint>Changing the password signs out every other browser. Forgotten it? On the server,
run <code>docker exec stevefax stevefax reset-password</code> to turn sign-in off.</p>"""
        else:
            warning = """<p class=warn role=note><strong>No sign-in.</strong> Anyone who can open stevefax can
change these settings. Set a password under <a href=#sign-in>Sign-in</a>, keep stevefax on your own
network and don't open it to the internet.</p>"""
            token = """<p class=hint>This page shows the token only once sign-in is on. Until then, read it
on the server running stevefax: <code>docker exec stevefax grep flash_token /data/settings.json</code>.</p>"""
            sign_in = """<form method=post action=/settings/password class=add>
<label>Password <input name=new type=password autocomplete=new-password minlength=8 required></label>
<label>Password again <input name=repeat type=password autocomplete=new-password minlength=8 required></label>
<button>Turn sign-in on</button></form>
<p class=hint>One password for these settings, at least 8 characters. The pages and the remote
stay open without it. stevefax keeps only a scrambled copy (a scrypt hash) in settings.json.</p>"""
        return with_brand(f"""<!doctype html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width, initial-scale=1"><title>stevefax settings</title>
<meta name=description content="Settings for stevefax: feeds, screens, weather, TV listings,
Home Assistant, Plex and Jellyfin.">
<link rel=icon href="/static/favicon.svg" type="image/svg+xml">
<link rel=stylesheet href=/static/settings.css></head><body><div class=wrap>
<header><h1>{html.escape(feeds.brand.name)} settings</h1><p><a href=/>Back to the pages</a></p>
<p class=hint>This runs stevefax, free software under the AGPL-3.0: get the
<a href=https://github.com/seeburginrun/stevefax>source code</a>.</p>
{warning}{err}</header>
<nav class=toc aria-label="Settings sections"><ul>
<li><a href=#name>Name and icon</a></li><li><a href=#feeds>Feeds</a></li>
<li><a href=#pages>Pages</a></li><li><a href=#screens>Screens</a></li>
<li><a href=#weather>Weather</a></li>
<li><a href=#tv>TV listings</a></li><li><a href=#home-assistant>Home Assistant</a></li>
<li><a href=#plex>Plex</a></li><li><a href=#jellyfin>Jellyfin</a></li><li><a href=#charts>Pop charts</a></li>
<li><a href=#mealie>Recipes</a></li><li><a href=#speedtest>Broadband</a></li>
<li><a href=#adblock>Ad blocking</a></li>
<li><a href=#diary>Diary</a></li><li><a href=#server>Home server</a></li>
<li><a href=#newsflash>Newsflash</a></li><li><a href=#sign-in>Sign-in</a></li>
<li><a href=#https>HTTPS</a></li><li><a href=#backup>Back up</a></li></ul></nav>
<main>
<section id=name><h2>Name and icon</h2>
<form method=post action=/settings/name class=add>
<label>Name <input name=name maxlength=11 value="{html.escape(feeds.brand.name)}" placeholder=stevefax></label>
<button>Save</button></form>
<p class=hint>Up to 11 letters, numbers, spaces or hyphens, on the index page's logo and the browser
tab. Leave it empty for stevefax. <strong>The top row of every page has room for only the first 8
characters</strong>, so "Burgin Text" shows there as "Burgin T". Screens show a new name within 5 seconds.</p>
<form method=post action=/settings/icon enctype=multipart/form-data class=add>
<label>Icon <input name=icon type=file accept=image/png,image/jpeg,image/gif,image/webp></label>
<button>Upload</button></form>
{back_to_steve}
<p class=hint>The icon replaces Steve next to the name and becomes the browser tab icon. <strong>On the
logo it's only 6 by 3 block-graphic cells (12 by 9 pixels), so a detailed photo turns into coloured
noise.</strong> Use a simple, bold, square picture: one shape in a few strong colours. The tab icon
changes when a browser reloads the page.</p>
</section>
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
number shows nothing. stevefax also stops asking the server behind a page while the page is off.</p>
</section>
<section id=screens><h2>Screens</h2>
<p class=hint>Name a screen in its address, such as <code>/?screen=kitchen</code>. Browsers without
a name share "default". Each screen has two switches: the remote, and the other buttons. With both
switches off, the screen fills its display (kiosk mode). A screen picks up changes within 5
seconds. You can also fix a screen's CRT, shape, TV mode, music and style, or leave them to the
screen's own buttons. <strong>Alarm</strong> powers the screen on at that time and starts its music, on the
alarm days (every day if you leave them to the screen). The browser has to be open then.
<code>&amp;kiosk=1</code> starts a new screen with both switches off. For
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
<section id=jellyfin><h2>Jellyfin</h2><p class=where>Page 850, beside Plex</p>
<form method=post action=/settings/jellyfin class=add>
<label>Address <input name=url type=url value="{html.escape(feeds.jellyfin.url)}"
placeholder=http://192.168.1.20:8096></label>
<label>API key <input name=token type=password autocomplete=off
placeholder="{"Saved: leave empty to keep it" if feeds.jellyfin.token else "Dashboard, API Keys"}"></label>
<label class=check><input type=checkbox name=announce value=1{" checked" if feeds.jellyfin.announce else ""}>
A newsflash on every screen when something starts playing</label>
<button>Save</button></form>
<p class=hint>Page 850 shows what's playing on Jellyfin, after anything on Plex. The API key stays
in settings.json on this server. Leave the address empty to turn it off.
{f"<br><span class=err>{html.escape(feeds.jellyfin.error)}</span>" if feeds.jellyfin.error else ""}</p>
</section>
<section id=charts><h2>Pop charts</h2><p class=where>Page 480</p>
<form method=post action=/settings/charts class=add>
<label>Service <select name=service>{charts_options}</select></label>
<label>Username <input name=user maxlength=40 value="{html.escape(feeds.charts.user)}" autocomplete=off></label>
<label>Last.fm API key <input name=key type=password autocomplete=off
placeholder="{"Saved: leave empty to keep it" if feeds.charts.key else "Not needed for Libre.fm"}"></label>
<button>Save</button></form>
<p class=hint>Page 480 shows the songs and artists you played most in the last 7 days, from your
scrobbles. Last.fm needs a free API key: make one at
<a href=https://www.last.fm/api/account/create>last.fm/api/account/create</a>. Libre.fm needs only your
username. The key stays in settings.json on this server. stevefax reads your charts once an hour. Leave
the username empty to turn it off.
{f"<br><span class=err>{html.escape(feeds.charts.error)}</span>" if feeds.charts.error else ""}</p>
</section>
<section id=mealie><h2>Recipes</h2><p class=where>Page 472</p>
<form method=post action=/settings/mealie class=add>
<label>Mealie address <input name=url type=url value="{html.escape(feeds.mealie.url)}"
placeholder=http://192.168.1.20:9925></label>
<label>API token <input name=token type=password autocomplete=off
placeholder="{"Saved: leave empty to keep it" if feeds.mealie.token else "Your Mealie profile, API Tokens"}"></label>
<button>Save</button></form>
<p class=hint>Page 472 shows today's dinner from your Mealie meal plan, with its ingredients and method. With
no dinner planned, it shows the day's other meals. {kept("token", feeds.mealie)}</p>
</section>
<section id=speedtest><h2>Broadband</h2><p class=where>Page 473</p>
<form method=post action=/settings/speedtest class=add>
<label>Speedtest Tracker address <input name=url type=url value="{html.escape(feeds.speedtest.url)}"
placeholder=http://192.168.1.20:8765></label>
<label>API token <input name=token type=password autocomplete=off
placeholder="{"Saved: leave empty to keep it" if feeds.speedtest.token else "With permission to read results"}"></label>
<button>Save</button></form>
<p class=hint>Page 473 shows your latest speed test and the week's daily averages. Give the token only
permission to read results. {kept("token", feeds.speedtest)}</p>
</section>
<section id=adblock><h2>Ad blocking</h2><p class=where>Page 474</p>
<form method=post action=/settings/adblock class=add>
<label>Service <select name=service>{adblock_options}</select></label>
<label>Address <input name=url type=url value="{html.escape(feeds.adblock.url)}"
placeholder=http://192.168.1.20></label>
<label>Username (AdGuard Home only)
<input name=user maxlength=100 value="{html.escape(feeds.adblock.user)}" autocomplete=off></label>
<label>Password <input name=token type=password autocomplete=off
placeholder="{"Saved: leave empty to keep it" if feeds.adblock.token else "Pi-hole: use an app password"}"></label>
<label class=check><input type=checkbox name=show_top value=1{tick(feeds.adblock.show_top)}>
Show the most-blocked sites</label>
<button>Save</button></form>
<p class=hint>Page 474 shows the last day's queries and the share blocked, read every 5 minutes. Pi-hole needs
version 6. <strong>The most-blocked list hints at what people on your network browse</strong>, and anyone who can
open stevefax can read it, so it starts off. {kept("password", feeds.adblock)}</p>
</section>
<section id=diary><h2>Diary</h2><p class=where>Page 475</p>
<form method=post action=/settings/diary class=add>
<label>iCal (.ics) addresses, one per line (up to 5)
<textarea name=urls rows=3 autocomplete=off spellcheck=false placeholder="{diary_saved}"></textarea></label>
<button>Save</button> <button name=off value=1>Turn it off</button></form>
<p class=hint>Page 475 shows the next 7 days from your calendars, read every 15 minutes. In Google Calendar, use a
calendar's <strong>secret address in iCal format</strong>; other calendar apps call it a share or subscribe link.
<strong>Anyone who can open stevefax can read the page.</strong> The addresses stay in settings.json on this server
and never show here. To change one, enter them all again.
{f"<br><span class=err>{html.escape(feeds.diary.error)}</span>" if feeds.diary.error else ""}</p>
</section>
<section id=server><h2>Home server</h2><p class=where>Page 477</p>
<form method=post action=/settings/server class=add>
<label>Unraid address <input name=url type=url value="{html.escape(feeds.server.url)}"
placeholder=http://192.168.1.20></label>
<label>API key <input name=token type=password autocomplete=off
placeholder="{"Saved: leave empty to keep it" if feeds.server.token else "Unraid settings, API Keys"}"></label>
<button>Save</button></form>
<p class=hint>Page 477 shows the array, each disk and your containers, read every 5 minutes. It needs Unraid 7.2 or
later. In Unraid, go to Settings, Management Access, API Keys, and give the key read-only permission for the array,
disks, info and Docker. {kept("API key", feeds.server)}</p>
</section>
<section id=newsflash><h2>Newsflash</h2>
<p class=hint>Home Assistant (or anything else) can put a flashing message on every screen:
<code>POST http://{host}/api/flash</code> with the header
<code>Authorization: Bearer &lt;token&gt;</code> and a body such as
<code>{{"title": "Doorbell", "text": "Someone is at the front door", "seconds": 30}}</code>.
An empty text clears it.</p>
{token}
</section>
<section id=sign-in><h2>Sign-in</h2>
{sign_in}
</section>
<section id=https><h2>HTTPS</h2>
{https_section(request)}
</section>
<section id=backup><h2>Back up</h2>
<p><a href=/settings/backup download>Download a backup</a></p>
<p class=hint>One file with your feeds, pages, screens, name, icon and the addresses of your servers. It leaves out
every password, token and API key, the diary's calendar addresses, sign-in and HTTPS. A feed whose address holds a
private key keeps it, so look after the file.</p>
<form method=post action=/settings/restore enctype=multipart/form-data class=add>
<label>Backup file <input name=file type=file accept=.json,application/json required></label>
<button>Restore</button></form>
<p class=hint>Restoring replaces your feeds and those settings. Then enter the tokens it asks for.</p>
</section>
</main></div></body></html>""")

    def https_section(request: Request) -> str:
        saved = tls.saved()
        now = MODES[running[0]].split(":")[0] if running[0] != "off" else "Off (plain HTTP)"
        status = f"<p class=where>Running now: {html.escape(now)}</p>"
        if running[1]:
            status += f"<p class=err role=alert>{html.escape(running[1])}</p>"
        if saved["mode"] != running[0]:
            status += (
                "<form method=post action=/settings/restart class=add><p class=warn role=note><strong>Saved: "
                f"{html.escape(MODES[saved['mode']])}.</strong> It takes effect when stevefax restarts. After the"
                " restart, open stevefax at <code>https://</code> (or <code>http://</code> to go back), and change"
                " the address on kiosk screens and in Home Assistant's newsflash command.</p>"
                "<button>Restart now</button></form>"
            )
        radios = "".join(
            f"<label class=check><input type=radio name=mode value={k}{' checked' if saved['mode'] == k else ''}>"
            f" {html.escape(v)}</label>"
            for k, v in MODES.items()
        )
        host = (request.url.hostname or "").lower()
        names = " ".join(saved["names"]) or " ".join(n for n in (host, "localhost") if n)
        cert_link = (
            "<p class=hint>Download <a href=/certificate.pem>the self-signed certificate</a> and add it to each"
            " phone, computer and kiosk as a trusted certificate, or each browser warns before opening stevefax.</p>"
            if saved["mode"] == "self"
            else ""
        )
        return f"""{status}
<form method=post action=/settings/https class=add>
{radios}
<label>Your own certificate: file name <input name=cert value="{html.escape(saved["cert"])}"></label>
<label>Your own certificate: key file name <input name=key value="{html.escape(saved["key"])}"></label>
<label>Self-signed: the names and addresses you open stevefax at
<input name=names value="{html.escape(names)}" placeholder="stevefax.local 192.168.1.20"></label>
<button>Save</button></form>
{cert_link}
<p class=hint><strong>Your own certificate:</strong> put the certificate (with its chain) and its key in
the <code>tls</code> folder in stevefax's data folder (on Unraid,
<code>/mnt/user/appdata/stevefax/tls</code>), such as Let's Encrypt's fullchain.pem and privkey.pem.
<strong>Self-signed:</strong> stevefax makes a certificate for the names and addresses you list, valid for
825 days. Browsers warn until you trust it on each device. <strong>Reverse proxy:</strong> stevefax stays
on plain HTTP and trusts the proxy's X-Forwarded headers, such as Nginx Proxy Manager, Caddy, Traefik or
<code>tailscale serve</code>. Keep its port closed to everything except the proxy.</p>
<p class=hint>HTTPS uses the same port as before. If a certificate won't load, stevefax starts on plain HTTP
so you can fix it here. Locked out? On the server, run <code>docker exec stevefax stevefax https-off</code>
and restart the container.</p>"""

    @app.post("/settings/https")
    async def https_settings(
        request: Request, mode: str = Form("off"), cert: str = Form(""), key: str = Form(""), names: str = Form("")
    ):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        if err := tls.configure(mode, cert, key, names):
            return RedirectResponse(f"/settings?error={quote(err)}#https", status_code=303)
        return RedirectResponse("/settings#https", status_code=303)

    @app.post("/settings/restart")
    async def restart(request: Request):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        # stop cleanly; Docker's restart policy (unless-stopped in the template) starts stevefax again
        asyncio.get_running_loop().call_later(1, os.kill, os.getpid(), signal.SIGTERM)
        return HTMLResponse(
            "<!doctype html><meta charset=utf-8><link rel=stylesheet href=/static/settings.css>"
            '<div class="wrap one"><main><p>stevefax is restarting. Open it again in a few seconds at its'
            " <code>https://</code> or <code>http://</code> address.</p></main></div>"
        )

    @app.get("/certificate.pem")
    async def certificate():  # type: ignore[no-untyped-def]
        f = tls.dir / "self-signed.pem"
        if not f.is_file():
            return JSONResponse({"error": "no self-signed certificate"}, status_code=404)
        return FileResponse(f, media_type="application/x-pem-file", filename="stevefax.pem")

    @app.post("/settings/name")
    async def name_settings(request: Request, name: str = Form("")):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        if err := feeds.brand.set_name(name):
            return RedirectResponse(f"/settings?error={quote(err)}", status_code=303)
        return RedirectResponse("/settings#name", status_code=303)

    @app.post("/settings/icon")
    async def icon_settings(request: Request, icon: UploadFile):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        if err := feeds.brand.set_icon(await icon.read(MAX_UPLOAD + 1)):
            return RedirectResponse(f"/settings?error={quote(err)}", status_code=303)
        return RedirectResponse("/settings#name", status_code=303)

    @app.post("/settings/icon/clear")
    async def icon_clear(request: Request):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        feeds.brand.clear_icon()
        return RedirectResponse("/settings#name", status_code=303)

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
            options = {k: str(form.get(k, "")) for k in (*OPTIONS, "alarm")}
            feeds.screens.set(name, remote == "1", controls == "1", options)
        return RedirectResponse("/settings#screens", status_code=303)

    @app.get("/api/screen")
    async def screen_check(name: str = "default", kiosk: int = 0) -> JSONResponse:
        shows = {**feeds.screens.check_in(name, bool(kiosk)), "brand": feeds.brand.name}
        return JSONResponse(shows, headers={"Cache-Control": "no-store"})

    @app.post("/settings/plex")
    async def plex_settings(request: Request, url: str = Form(""), token: str = Form(""), announce: str = Form("")):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        if err := feeds.plex.configure(url, token, announce == "1"):
            return RedirectResponse(f"/settings?error={quote(err)}", status_code=303)
        async with httpx.AsyncClient(timeout=10, transport=feeds.transport) as client:
            await feeds.plex.refresh(client)
        return RedirectResponse("/settings#plex", status_code=303)

    @app.post("/settings/charts")
    async def charts_settings(
        request: Request, service: str = Form("lastfm"), user: str = Form(""), key: str = Form("")
    ):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        if err := feeds.charts.configure(service, user, key):
            return RedirectResponse(f"/settings?error={quote(err)}#charts", status_code=303)
        async with httpx.AsyncClient(timeout=15, transport=feeds.transport) as client:
            await feeds.charts.refresh(client, force=True)
        return RedirectResponse("/settings#charts", status_code=303)

    async def save_source(request: Request, source: Source, url: str, token: str, **extra: object) -> Response:
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        if err := source.configure(url, token, **extra):
            return RedirectResponse(f"/settings?error={quote(err)}#{source.KEY}", status_code=303)
        async with httpx.AsyncClient(timeout=15, transport=feeds.transport) as client:
            await source.refresh(client, force=True)
        return RedirectResponse(f"/settings#{source.KEY}", status_code=303)

    @app.post("/settings/mealie")
    async def mealie_settings(request: Request, url: str = Form(""), token: str = Form("")) -> Response:
        return await save_source(request, feeds.mealie, url, token)

    @app.post("/settings/speedtest")
    async def speedtest_settings(request: Request, url: str = Form(""), token: str = Form("")) -> Response:
        return await save_source(request, feeds.speedtest, url, token)

    @app.post("/settings/server")
    async def server_settings(request: Request, url: str = Form(""), token: str = Form("")) -> Response:
        return await save_source(request, feeds.server, url, token)

    @app.post("/settings/diary")
    async def diary_settings(request: Request, urls: str = Form(""), off: str = Form("")) -> Response:
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        if off or urls.strip():
            if err := feeds.diary.configure([] if off else urls.splitlines()):
                return RedirectResponse(f"/settings?error={quote(err)}#diary", status_code=303)
            async with httpx.AsyncClient(timeout=15, transport=feeds.transport) as client:
                await feeds.diary.refresh(client, force=True)
        return RedirectResponse("/settings#diary", status_code=303)

    @app.get("/settings/backup")
    async def backup_file() -> JSONResponse:
        name = f"stevefax-backup-{time.strftime('%Y-%m-%d')}.json"
        headers = {"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"}
        return JSONResponse(backup.make(feeds, version("stevefax")), headers=headers)

    @app.post("/settings/restore")
    async def restore(request: Request, file: UploadFile) -> Response:
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        raw = await file.read(backup.MAX_BYTES + 1)
        try:
            data = json.loads(raw) if len(raw) <= backup.MAX_BYTES else None
        except (ValueError, RecursionError):
            data = None
        err, todo = backup.restore(feeds, data)
        if err:
            return RedirectResponse(f"/settings?error={quote(err)}#backup", status_code=303)
        await feeds.refresh()
        note = "Your backup is back." + (f" Still to do: {'; '.join(todo)}." if todo else "")
        return RedirectResponse(f"/settings?note={quote(note)}", status_code=303)

    @app.post("/settings/adblock")
    async def adblock_settings(
        request: Request,
        service: str = Form("adguard"),
        url: str = Form(""),
        user: str = Form(""),
        token: str = Form(""),
        show_top: str = Form(""),
    ) -> Response:
        extra = {"service": service, "user": user, "show_top": show_top == "1"}
        return await save_source(request, feeds.adblock, url, token, **extra)

    @app.post("/settings/jellyfin")
    async def jellyfin_settings(request: Request, url: str = Form(""), token: str = Form(""), announce: str = Form("")):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        if err := feeds.jellyfin.configure(url, token, announce == "1"):
            return RedirectResponse(f"/settings?error={quote(err)}", status_code=303)
        async with httpx.AsyncClient(timeout=10, transport=feeds.transport) as client:
            await feeds.jellyfin.refresh(client)
        return RedirectResponse("/settings#jellyfin", status_code=303)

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
    import ssl
    import sys
    import urllib.request

    import uvicorn

    data = Path(os.environ.get("STEVEFAX_DATA", "data"))
    port = int(os.environ.get("STEVEFAX_PORT", "8750"))
    command = sys.argv[1:]
    if command == ["healthcheck"]:  # Docker's health check: plain HTTP, or HTTPS with any certificate
        for url in (f"http://127.0.0.1:{port}/healthz", f"https://127.0.0.1:{port}/healthz"):
            try:
                urllib.request.urlopen(url, timeout=4, context=ssl._create_unverified_context())  # noqa: S310
                return
            except OSError:
                continue
        sys.exit(1)
    if command in (["reset-password"], ["https-off"]):
        if command == ["reset-password"]:
            Auth(data).clear()
            print("Sign-in is off. Open /settings to set a new password.")
        else:
            TLS(data).turn_off()
            print("HTTPS is off from the next start. Restart the container, then open http://.")
        if getattr(os, "geteuid", lambda: 1)() == 0:  # docker exec runs as root: hand the file back to the app's user
            st = data.stat()
            os.chown(data / "settings.json", st.st_uid, st.st_gid)
        return
    mode, args, error = TLS(data).start()
    if error:
        print(error, file=sys.stderr)
    uvicorn.run(
        create_app(data, running=(mode, error)),
        host=os.environ.get("STEVEFAX_HOST", "0.0.0.0"),
        port=port,
        **args,
    )
