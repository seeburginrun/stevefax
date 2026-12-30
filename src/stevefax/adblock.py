"""Ad blocking for page 474, from AdGuard Home or Pi-hole 6: queries, the share blocked and,
only if you ask for it, the most-blocked sites.

That list hints at what people on the network browse, so it starts off. While it's off, stevefax
throws the names away (AdGuard Home always sends them) or never asks for them (Pi-hole).
"""

from typing import Any

import httpx

from stevefax.source import Source

SERVICES = {"adguard": "AdGuard Home", "pihole": "Pi-hole"}
TOP = 10
DAY_MS = 86_400_000


class AdBlock(Source):
    KEY, SECRET = "adblock", "password"
    EVERY_S = 0  # every time the feeds are read: 5 minutes

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.service: str = self.saved.get("service", "adguard")
        self.user: str = self.saved.get("user", "")
        self.show_top: bool = self.saved.get("show_top", False)
        self.forget()

    def forget(self) -> None:
        self.queries = self.blocked = 0
        self.period = ""
        self.top: list[tuple[str, int]] = []

    @property
    def LABEL(self) -> str:  # type: ignore[override]  # noqa: N802
        return SERVICES[self.service]

    @property
    def on(self) -> bool:
        return bool(self.url) and self.enabled  # both can run without a password

    def configure(self, url: str, token: str, **extra: Any) -> str | None:
        service, user, show_top = extra["service"], extra["user"].strip(), extra["show_top"]
        if service not in SERVICES:
            return "Pick AdGuard Home or Pi-hole."
        if service != self.service and self.token and url.strip() and not token.strip():
            return f"Enter the {SERVICES[service]} password."
        before, self.service = self.service, service
        if err := super().configure(url, token, service=service, user=user, show_top=show_top):
            self.service = before
            return err
        self.user, self.show_top = user, show_top
        return None

    async def read(self, client: httpx.AsyncClient) -> None:
        await (self._pihole(client) if self.service == "pihole" else self._adguard(client))

    async def _adguard(self, client: httpx.AsyncClient) -> None:
        auth = httpx.BasicAuth(self.user, self.token) if self.user else None
        try:
            s = await self.get(client, "/control/stats", params={"recent": DAY_MS}, auth=auth)
        except httpx.HTTPStatusError as e:
            if e.response.status_code != 400:
                raise
            s = await self.get(client, "/control/stats", auth=auth)  # it keeps less than a day
        kinds = ("num_blocked_filtering", "num_replaced_safebrowsing", "num_replaced_parental")
        self.queries, self.blocked = int(s["num_dns_queries"]), sum(int(s.get(k) or 0) for k in kinds)
        n, unit = len(s.get("dns_queries") or []), "days" if s.get("time_units") == "days" else "hours"
        self.period = f"Last {n} {unit}" if n else "Recent"
        rows = s.get("top_blocked_domains") or []
        self.top = [(str(k), int(v)) for row in rows for k, v in row.items()][:TOP] if self.show_top else []

    async def _pihole(self, client: httpx.AsyncClient) -> None:
        r = await client.post(f"{self.url}/api/auth", json={"password": self.token}, follow_redirects=False)
        r.raise_for_status()
        sid = r.json()["session"].get("sid")  # none when Pi-hole has no password
        headers = {"X-FTL-SID": sid} if sid else {}
        try:
            q = (await self.get(client, "/api/stats/summary", headers=headers))["queries"]
            top = []
            if self.show_top:
                params = {"blocked": "true", "count": TOP}
                top = (await self.get(client, "/api/stats/top_domains", params=params, headers=headers))["domains"]
        finally:
            if sid:  # Pi-hole allows only a few sessions at a time
                await client.delete(f"{self.url}/api/auth", headers=headers, follow_redirects=False)
        self.queries, self.blocked, self.period = int(q["total"]), int(q["blocked"]), "Last 24 hours"
        self.top = [(str(d["domain"]), int(d["count"])) for d in top][:TOP]
