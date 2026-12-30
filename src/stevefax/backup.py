"""Back up and restore: the feeds and settings as one JSON file, without any password or token.

What goes in is a list of named fields, so a secret added later stays out unless someone adds it here.
Restoring goes through the same checks as the settings page's own forms.
"""

import base64
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from stevefax.feeds import SWITCHES, Feed, Feeds, validate
from stevefax.screens import MAX_SCREENS, NAME

APP, FORMAT = "stevefax", 1
MAX_BYTES = 8 * 1024 * 1024
WAITING = "{}: enter its {} again"


def make(feeds: Feeds, version: str) -> dict[str, Any]:
    f = feeds
    return {
        "app": APP, "backup": FORMAT, "version": version, "saved": datetime.now(UTC).isoformat(),
        "feeds": [{"name": x.name, "url": x.url, "page": x.page} for x in f.feeds],
        "pages": f.switches,
        "name": f.brand.name,
        "icon": base64.b64encode(f.brand.icon_file.read_bytes()).decode() if f.brand.has_icon else "",
        "weather": f.weather.place,
        "tv": {"country": f.tv.country, "channels": f.tv.channels},
        "screens": f.screens.screens,
        "ha": {"url": f.home.url, "entities": f.home.entities},
        "plex": {"url": f.plex.url, "announce": f.plex.announce},
        "jellyfin": {"url": f.jellyfin.url, "announce": f.jellyfin.announce},
        "charts": {"service": f.charts.service, "user": f.charts.user},
        "mealie": {"url": f.mealie.url}, "speedtest": {"url": f.speedtest.url}, "server": {"url": f.server.url},
        "adblock": {"url": f.adblock.url, "service": f.adblock.service, "user": f.adblock.user,
                    "show_top": f.adblock.show_top},
        "diary": {"calendars": len(f.diary.urls)},  # how many: the addresses are as good as passwords
    }  # fmt: skip


def _checked_feeds(raw: Any) -> list[Feed]:
    out: list[Feed] = []
    for x in raw:
        name, url, page = str(x["name"]), str(x["url"]), int(x["page"])
        if err := validate(name, url, page, out):
            raise ValueError(f"The feed {name[:20]}: {err}")
        out.append(Feed(name.strip(), url.strip(), page))
    return out


def restore(feeds: Feeds, b: Any) -> tuple[str | None, list[str]]:
    """Put a backup back. An error, when nothing has changed; or None and what's left to do by hand."""
    if not isinstance(b, dict) or b.get("app") != APP or b.get("backup") != FORMAT:
        return "That isn't a stevefax backup.", []
    try:  # check everything whose shape matters before changing anything
        new = _checked_feeds(b["feeds"])
        place = b["weather"]
        if place is not None:
            place = {"name": str(place["name"])[:60], "lat": float(place["lat"]), "lon": float(place["lon"])}
        icon = base64.b64decode(str(b.get("icon") or ""), validate=True)
        switches = {k: bool(b["pages"].get(k, True)) for k in SWITCHES}
        screens = {str(k): dict(v) for k, v in b["screens"].items() if NAME.match(str(k))}
        tv, ha, plex, jelly, charts = (dict(b[k]) for k in ("tv", "ha", "plex", "jellyfin", "charts"))
        channels, entities = [str(c) for c in tv["channels"]], [str(e) for e in ha["entities"]]
        parts = {k: dict(b[k]) for k in ("mealie", "speedtest", "server", "adblock")}
    except ValueError as e:
        return str(e) if str(e).startswith("The feed ") else "That backup is damaged.", []
    except (KeyError, TypeError, AttributeError):
        return "That backup is damaged.", []

    stories = {f.url: f for f in feeds.feeds}
    feeds.feeds = [stories[f.url].moved(f) if f.url in stories else f for f in new]
    feeds.save()
    feeds.weather.set_place(place)
    for name, s in list(screens.items())[:MAX_SCREENS]:
        feeds.screens.check_in(name, False)
        feeds.screens.set(name, bool(s.get("remote")), bool(s.get("controls")), {k: str(v) for k, v in s.items()})
    todo: list[str] = []

    def put(label: str, configure: Callable[[], str | None]) -> None:
        if err := configure():
            todo.append(f"{label}: {err}")

    put("Name", lambda: feeds.brand.set_name(str(b.get("name") or "")))
    if icon:
        put("Icon", lambda: feeds.brand.set_icon(icon))
    else:
        feeds.brand.clear_icon()
    put("TV listings", lambda: feeds.tv.configure(str(tv["country"] or ""), channels))
    # A secret saved here stays only when the backup has the address it was entered for
    addresses = [(feeds.home, ha), (feeds.plex, plex), (feeds.jellyfin, jelly)]
    addresses += [(s, parts[s.KEY]) for s in (feeds.mealie, feeds.speedtest, feeds.server, feeds.adblock)]
    for x, b_ in addresses:
        if x.url != b_.get("url") or getattr(x, "service", None) != b_.get("service"):
            x.token = ""
    put("Home Assistant", lambda: feeds.home.configure(str(ha["url"]), "", entities))
    put("Plex", lambda: feeds.plex.configure(str(plex["url"]), "", bool(plex.get("announce"))))
    put("Jellyfin", lambda: feeds.jellyfin.configure(str(jelly["url"]), "", bool(jelly.get("announce"))))
    if charts.get("user"):
        put("Pop charts", lambda: feeds.charts.configure(str(charts.get("service")), str(charts["user"]), ""))
    for source in (feeds.mealie, feeds.speedtest, feeds.server):
        put(source.LABEL, lambda s=source: s.configure(str(parts[s.KEY].get("url") or ""), ""))
    ad = parts["adblock"]
    extra = {"service": str(ad.get("service") or "adguard"), "user": str(ad.get("user") or ""),
             "show_top": bool(ad.get("show_top"))}  # fmt: skip
    put("Ad blocking", lambda: feeds.adblock.configure(str(ad.get("url") or ""), "", **extra))
    feeds.set_switches(switches)
    waiting = [(feeds.home, "Home Assistant", "token"), (feeds.plex, "Plex", "token")]
    waiting += [(feeds.jellyfin, "Jellyfin", "API key")]
    waiting += [(s, s.LABEL, s.SECRET) for s in (feeds.mealie, feeds.speedtest, feeds.server, feeds.adblock)]
    todo += [WAITING.format(label, secret) for x, label, secret in waiting if x.url and not x.token]
    calendars = (b.get("diary") or {}).get("calendars") if isinstance(b.get("diary"), dict) else 0
    if calendars and not feeds.diary.urls:
        todo.append("Diary: enter its calendar addresses again")
    return None, todo
