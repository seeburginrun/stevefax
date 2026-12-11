"""Screens: each browser showing stevefax names itself (``?screen=flipboard``, or "default")
and asks every few seconds whether to show its remote control and its other buttons. The
settings page switches them for each screen; with both off the screen is in kiosk mode."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

NAME = re.compile(r"^[a-z0-9-]{1,30}$")
MAX_SCREENS = 30


class Screens:
    def __init__(self, data: Path) -> None:
        self.file = data / "settings.json"
        self.screens: dict[str, dict[str, bool]] = self._read().get("screens") or {}
        self.seen: dict[str, str] = {}  # name -> ISO time, this run only

    def _read(self) -> dict[str, Any]:
        return json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}

    def _save(self) -> None:
        s = self._read()
        s["screens"] = self.screens
        self.file.write_text(json.dumps(s, indent=1), encoding="utf-8")

    def check_in(self, name: str, kiosk: bool) -> dict[str, bool]:
        """What a screen shows; a new one starts as its address asks (``?kiosk=1``: nothing)."""
        name = name.strip().lower()
        if not NAME.match(name):
            name = "default"
        if name not in self.screens and len(self.screens) < MAX_SCREENS:
            self.screens[name] = {"remote": not kiosk, "controls": not kiosk}
            self._save()
        self.seen[name] = datetime.now(UTC).isoformat()
        return self.screens.get(name, {"remote": not kiosk, "controls": not kiosk})

    def set(self, name: str, remote: bool, controls: bool) -> None:
        if name in self.screens:
            self.screens[name] = {"remote": remote, "controls": controls}
            self._save()

    def forget(self, name: str) -> None:
        if self.screens.pop(name, None) is not None:
            self.seen.pop(name, None)
            self._save()
