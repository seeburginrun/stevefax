"""Your home server, page 477: Unraid's array, disks and containers.

Reads Unraid's own GraphQL API (Unraid 7.2 or later, or the Unraid Connect plugin). Its schema has
changed between versions, so each part is asked for on its own and left out if this one lacks it.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from stevefax.feeds import clean
from stevefax.source import Source

DISK = "{ name status temp numErrors fsSize fsUsed }"
KINDS = {"parities": "Parity", "disks": "Array", "caches": "Pools"}


@dataclass
class Disk:
    name: str
    kind: str  # a key of KINDS
    status: str
    temp: int | None  # none while it's asleep
    errors: int
    size: int  # KB, 0 when it has no file system of its own (parity)
    used: int


def _int(v: Any) -> int:
    return int(float(v or 0))  # its big numbers come as text


class Server(Source):
    KEY, LABEL, SECRET = "server", "Unraid", "API key"
    EVERY_S = 0  # every time the feeds are read: 5 minutes

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.forget()

    def forget(self) -> None:
        self.name = self.state = ""
        self.size = self.used = 0  # KB
        self.boot: datetime | None = None
        self.cpu: float | None = None
        self.memory: float | None = None
        self.disks: list[Disk] = []
        self.containers: list[tuple[str, bool]] = []  # name, running?

    async def ask(self, client: httpx.AsyncClient, query: str) -> dict[str, Any] | None:
        """One query's data, or None when this server can't answer it."""
        r = await client.post(f"{self.url}/graphql", json={"query": query}, follow_redirects=False,
                              headers={"x-api-key": self.token, "apollo-require-preflight": "true"})  # fmt: skip
        if r.status_code == 400:
            return None  # a field it doesn't have
        r.raise_for_status()
        body = r.json()
        return None if body.get("errors") else body.get("data")

    async def read(self, client: httpx.AsyncClient) -> None:
        got = await self.ask(client, "{ array { state } }")
        if not got:
            raise ValueError("no answer about the array")  # a key without permission lands here
        state = str(got["array"]["state"])
        cap = await self.ask(client, "{ array { capacity { kilobytes { used total } } } }")
        kb = cap["array"]["capacity"]["kilobytes"] if cap else {}
        os_ = await self.ask(client, "{ info { os { hostname uptime } } }")
        os_ = (os_ or {}).get("info", {}).get("os") or {}
        load = (await self.ask(client, "{ metrics { cpu { percentTotal } memory { percentTotal } } }") or {}).get(
            "metrics"
        )
        disks: list[Disk] = []
        for kind in KINDS:
            for d in ((await self.ask(client, f"{{ array {{ {kind} {DISK} }} }}")) or {}).get("array", {}).get(
                kind
            ) or []:
                if d.get("status") != "DISK_NP":  # an empty slot
                    temp = d.get("temp")
                    disks.append(Disk(clean(str(d.get("name") or "?")), kind, str(d.get("status") or ""),
                                      _int(temp) if temp is not None else None, _int(d.get("numErrors")),
                                      _int(d.get("fsSize")), _int(d.get("fsUsed"))))  # fmt: skip
        docker = await self.ask(client, "{ docker { containers { names state } } }")
        found = []
        for c in ((docker or {}).get("docker") or {}).get("containers") or []:
            names = c.get("names") or ["?"]
            found.append((clean(str(names[0])).lstrip("/"), str(c.get("state")).upper() == "RUNNING"))
        self.name, self.state = clean(str(os_.get("hostname") or "")), state
        self.size, self.used = _int(kb.get("total")), _int(kb.get("used"))
        self.boot = self._boot(os_.get("uptime"))
        self.cpu = (load or {}).get("cpu", {}).get("percentTotal")
        self.memory = (load or {}).get("memory", {}).get("percentTotal")
        self.disks, self.containers = disks, sorted(found, key=lambda c: (c[1], c[0].lower()))

    @staticmethod
    def _boot(value: Any) -> datetime | None:
        try:
            t = datetime.fromisoformat(str(value))
        except ValueError:
            return None
        return t if t.tzinfo else t.replace(tzinfo=UTC)


def size(kb: float) -> str:
    """1.4 TB, in the thousands disk makers and Unraid use."""
    n = kb * 1000
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000:
            return f"{n:.0f} {unit}"
        n /= 1000
    return f"{n:.1f} TB"
