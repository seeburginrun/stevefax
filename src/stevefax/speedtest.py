"""Broadband speeds for page 473, from Speedtest Tracker: the latest test and the week's averages.

Reads ``GET /api/v1/results`` with an API token that has the ``results:read`` permission.
Speedtest Tracker counts speeds in bytes a second and stamps results in its own time zone, so
days here are its days.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import httpx

from stevefax.source import Source


@dataclass
class Speed:
    when: str  # "2026-12-30 18:05:00"
    down: float  # Mbps
    up: float
    ping: float = 0


class Speedtest(Source):
    KEY, LABEL = "speedtest", "Speedtest Tracker"

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.forget()

    def forget(self) -> None:
        self.latest: Speed | None = None
        self.days: list[Speed] = []  # each day's average, oldest first

    async def read(self, client: httpx.AsyncClient) -> None:
        params = {"filter[status]": "completed", "filter[start_at]": str(date.today() - timedelta(days=6)),
                  "sort": "-created_at", "page[size]": "500"}  # fmt: skip
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/json"}
        body = await self.get(client, "/api/v1/results", params=params, headers=headers)
        tests = [Speed(str(r["created_at"]), float(r["download"] or 0) * 8 / 1e6, float(r["upload"] or 0) * 8 / 1e6,
                       float(r["ping"] or 0)) for r in body["data"]]  # fmt: skip
        by: dict[str, list[Speed]] = defaultdict(list)
        for t in tests:
            by[t.when[:10]].append(t)
        self.latest = tests[0] if tests else None
        self.days = [Speed(d, sum(t.down for t in by[d]) / len(by[d]), sum(t.up for t in by[d]) / len(by[d]))
                     for d in sorted(by)[-7:]]  # fmt: skip
