"""TV listings for the 600s, from epgshare01's free XMLTV guide for a country (about three days
ahead, with regional channels such as "BBC One S West HD"). The guide is fetched every 3 hours;
only the chosen channels' programmes are kept."""

import gzip
import json
import logging
import xml.etree.ElementTree as ET
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

log = logging.getLogger(__name__)

# epg.pw was tried first: its UK times are 8 hours out
GUIDE = "https://epgshare01.online/epgshare01/epg_ripper_{country}1.xml.gz"
FILE_CODES = {"GB": "UK"}  # the guide's own name for a country, where it differs
EVERY = timedelta(hours=3)
MAX_GZ = 30 * 1024 * 1024
MAX_XML = 400 * 1024 * 1024
MAX_CHANNELS = 20
DEFAULT_CHANNELS = {  # fmt: skip
    "GB": [
        "BBC One Lon HD",
        "BBC Two HD",
        "ITV1 HD",
        "Channel 4 HD",
        "Channel 5 HD",
        "BBC Three HD",
        "BBC Four HD",
        "ITV2 HD",
        "E4 HD",
        "More4 HD",
        "Film4 HD",
    ],
}


@dataclass
class Show:
    start: str  # ISO, UTC
    stop: str
    title: str
    desc: str = ""


@dataclass
class Guide:
    channels: dict[str, list[Show]] = field(default_factory=dict)  # chosen channel -> shows
    names: list[str] = field(default_factory=list)  # every channel in the country's guide
    fetched: str = ""


def xmltv_time(s: str) -> datetime:
    """``20261211200000 +0000`` as a UTC time."""
    t = datetime.strptime(s[:14], "%Y%m%d%H%M%S")
    off = s[15:].strip() or "+0000"
    sign = 1 if off[0] == "+" else -1
    delta = timedelta(hours=int(off[1:3]), minutes=int(off[3:5]))
    return (t - sign * delta).replace(tzinfo=UTC)


def parse(xml: bytes, wanted: list[str], now: datetime) -> Guide:
    """The wanted channels' shows from 3 hours ago to 30 hours ahead. A name used by more than
    one channel id (the guide repeats some) takes the id with the most shows."""
    root = ET.fromstring(xml)
    names = {c.get("id", ""): (c.findtext("display-name") or "").strip() for c in root.findall("channel")}
    progs = root.findall("programme")
    count = Counter(p.get("channel") for p in progs)
    best: dict[str, str] = {}
    for cid, name in names.items():
        if name in wanted and count[cid] > count.get(best.get(name, ""), -1):
            best[name] = cid
    ids = {cid: name for name, cid in best.items()}
    lo, hi = now - timedelta(hours=3), now + timedelta(hours=30)
    out: dict[str, list[Show]] = {n: [] for n in wanted if n in best}
    for p in progs:
        name = ids.get(p.get("channel", ""))
        if name is None:
            continue
        start, stop = xmltv_time(p.get("start", "")), xmltv_time(p.get("stop", ""))
        if stop < lo or start > hi:
            continue
        out[name].append(
            Show(
                start.isoformat(),
                stop.isoformat(),
                (p.findtext("title") or "").strip(),
                (p.findtext("desc") or "").strip(),
            )
        )
    for shows in out.values():
        shows.sort(key=lambda s: s.start)
    return Guide(out, sorted({n for n in names.values() if n}), now.isoformat())


class Listings:
    def __init__(self, data: Path) -> None:
        self.file = data / "settings.json"
        self.cache = data / "tv.json"
        s = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}
        tv = s.get("tv") or {}
        self.country: str = tv.get("country", "GB")
        self.channels: list[str] = tv.get("channels") or DEFAULT_CHANNELS.get(self.country, [])
        self.guide = Guide()
        self.error = ""
        if self.cache.exists():
            try:
                c = json.loads(self.cache.read_text(encoding="utf-8"))
                self.guide = Guide({k: [Show(**x) for x in v] for k, v in c["channels"].items()},
                                   c["names"], c["fetched"])  # fmt: skip
            except (ValueError, TypeError, KeyError):
                self.guide = Guide()

    def configure(self, country: str, channels: list[str]) -> str | None:
        country = country.strip().upper()
        if country and (len(country) != 2 or not country.isalpha()):
            return "The country is a two-letter code, such as GB, IE or US. Empty turns TV listings off."
        chans = [c.strip() for c in channels if c.strip()][:MAX_CHANNELS]
        if country != self.country:
            self.guide = Guide()
        self.country = country
        self.channels = chans or DEFAULT_CHANNELS.get(country, [])
        s = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}
        s["tv"] = {"country": self.country, "channels": self.channels}
        self.file.write_text(json.dumps(s, indent=1), encoding="utf-8")
        self.guide.fetched = ""  # fetch again with the new channels
        return None

    async def refresh(self, client: httpx.AsyncClient, now: datetime | None = None, force: bool = False) -> None:
        now = now or datetime.now(UTC)
        if not self.country:
            return
        if not force and self.guide.fetched and now - datetime.fromisoformat(self.guide.fetched) < EVERY:
            return
        try:
            body = b""
            url = GUIDE.format(country=FILE_CODES.get(self.country, self.country))
            async with client.stream("GET", url, timeout=120) as r:
                r.raise_for_status()
                async for chunk in r.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_GZ:
                        raise ValueError("guide is larger than 30 MB")
            xml = gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body
            if len(xml) > MAX_XML:
                raise ValueError("guide is too large")
            self.guide, self.error = parse(xml, self.channels, now), ""
            self.cache.write_text(json.dumps(asdict(self.guide)), encoding="utf-8")
        except (httpx.HTTPError, ValueError, OSError, ET.ParseError) as e:
            self.error = type(e).__name__
            log.warning("tv listings: %s", self.error)

    def now_next(self, channel: str, now: datetime) -> list[Show]:
        """The show on now (if any) and the ones after it."""
        return [s for s in self.guide.channels.get(channel, []) if datetime.fromisoformat(s.stop) > now]

    def settings(self) -> dict[str, Any]:
        return {"country": self.country, "channels": self.channels, "names": self.guide.names}
