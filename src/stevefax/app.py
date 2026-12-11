"""The web app: the teletext screen, its page API and the feeds settings page."""

import asyncio
import contextlib
import html
import os
from collections.abc import AsyncIterator
from pathlib import Path
from urllib.parse import quote, urlsplit

from fastapi import FastAPI, Form, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from stevefax.feeds import Feeds
from stevefax.pages import INDEX, Pages

STATIC = Path(__file__).parent / "static"


def create_app(data: Path, *, start_loop: bool = True, feeds: Feeds | None = None) -> FastAPI:
    feeds = feeds or Feeds(data)
    pages = Pages(feeds)

    @contextlib.asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        task = asyncio.create_task(feeds.loop()) if start_loop else None
        yield
        if task:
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
    async def settings(error: str = "") -> str:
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
        return f"""<!doctype html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width, initial-scale=1"><title>stevefax: feeds</title>
<link rel=stylesheet href=/static/settings.css></head><body><main>
<h1>stevefax feeds</h1><p><a href=/>Back to the pages</a></p>{err}
<table><thead><tr><th>Page</th><th>Name</th><th>Address</th><th>Stories</th><th></th></tr></thead>
<tbody>{rows}</tbody></table>
<h2>Add a feed</h2>
<form method=post action=/settings/add class=add>
<label>Name <input name=name maxlength=20 required placeholder=Business></label>
<label>RSS address <input name=url type=url required placeholder=https://feeds.bbci.co.uk/news/business/rss.xml></label>
<label>Page <input name=page type=number min=101 max=899 required placeholder=201></label>
<button>Add</button></form>
<p class=hint>Each feed uses its page for the headlines and the 29 pages after it for its stories,
so leave 30 pages between feeds. Feeds are fetched every 5 minutes.</p>
<form method=post action=/settings/refresh><button>Fetch all feeds now</button></form>
</main></body></html>"""

    @app.post("/settings/add")
    async def add(request: Request, name: str = Form(), url: str = Form(), page: int = Form()):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        if err := feeds.add(name, url, page):
            return RedirectResponse(f"/settings?error={quote(err)}", status_code=303)
        await feeds.refresh()
        return RedirectResponse("/settings", status_code=303)

    @app.post("/settings/remove")
    async def remove(request: Request, page: int = Form()):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        feeds.remove(page)
        return RedirectResponse("/settings", status_code=303)

    @app.post("/settings/refresh")
    async def refresh(request: Request):
        if not same_origin(request):
            return JSONResponse({"error": "cross-site form"}, status_code=403)
        await feeds.refresh()
        return RedirectResponse("/settings", status_code=303)

    @app.get("/healthz")
    async def healthz() -> dict[str, object]:
        return {"ok": True, "feeds": len(feeds.feeds), "index": INDEX}

    return app


def main() -> None:
    import uvicorn

    data = Path(os.environ.get("STEVEFAX_DATA", "data"))
    uvicorn.run(
        create_app(data),
        host=os.environ.get("STEVEFAX_HOST", "0.0.0.0"),
        port=int(os.environ.get("STEVEFAX_PORT", "8750")),
    )
