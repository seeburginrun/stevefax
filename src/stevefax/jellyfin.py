"""Jellyfin for page 850, beside Plex: the same page, settings and newsflash, with Jellyfin's API.

Sessions come from ``GET /Sessions``, with an API key made in Jellyfin's Dashboard > API Keys.
The key is kept in ``settings.json`` in the data folder and stays on the server.
"""

from typing import Any
from urllib.parse import quote

import httpx

from stevefax.plex import Playing, Plex

TICKS_PER_MS = 10_000  # Jellyfin counts time in 100-nanosecond ticks
KINDS = {"Episode": "episode", "Movie": "movie", "Audio": "track"}


def parse(s: dict[str, Any]) -> Playing:
    """One Jellyfin session with something playing."""
    m, ps = s["NowPlayingItem"], s.get("PlayState") or {}
    kind = KINDS.get(str(m.get("Type")), str(m.get("Type", "")).lower())
    p = Playing(str(m.get("Name", "")), thumb=str(m.get("Id", "")), kind=kind)
    p.key = f"{s.get('Id', '')}:{m.get('Id', '')}"
    if kind == "episode":
        p.subtitle = str(m.get("SeriesName", ""))
        se, ep = m.get("ParentIndexNumber"), m.get("IndexNumber")
        p.detail = f"S{int(se):02} E{int(ep):02}" if se is not None and ep is not None else ""
        p.thumb = str(m.get("SeriesId") or p.thumb)
    elif kind == "track":
        p.subtitle = str(m.get("AlbumArtist") or ", ".join(m.get("Artists") or []))
        p.detail = str(m.get("Album", ""))
        p.thumb = str(m.get("AlbumId") or p.thumb)
    elif m.get("ProductionYear"):
        p.detail = str(m["ProductionYear"])
    p.user, p.device = str(s.get("UserName", "")), str(s.get("DeviceName") or s.get("Client") or "")
    p.state = "paused" if ps.get("IsPaused") else "playing"
    p.offset = int(ps.get("PositionTicks") or 0) // TICKS_PER_MS
    p.duration = int(m.get("RunTimeTicks") or 0) // TICKS_PER_MS
    return p


class Jellyfin(Plex):
    KEY, LABEL, EXAMPLE = "jellyfin", "Jellyfin", "http://192.168.1.20:8096"

    def headers(self) -> dict[str, str]:
        return {"Authorization": f'MediaBrowser Token="{self.token}"', "Accept": "application/json"}

    async def sessions(self, client: httpx.AsyncClient) -> list[Playing]:
        r = await client.get(f"{self.url}/Sessions", params={"activeWithinSeconds": 960}, headers=self.headers())
        r.raise_for_status()
        return [parse(s) for s in r.json() if s.get("NowPlayingItem")]

    def poster_request(self, thumb: str) -> tuple[str, dict[str, Any]]:
        return f"{self.url}/Items/{quote(thumb, safe='')}/Images/Primary", {"maxWidth": 112, "maxHeight": 168}
