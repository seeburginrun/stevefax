"""Screens: each browser showing stevefax names itself (``?screen=kitchen``, or "default")
and asks every few seconds whether to show its remote control and its other buttons. The
settings page switches them for each screen; with both off the screen is in kiosk mode."""

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from stevefax import settings

NAME = re.compile(r"^[a-z0-9-]{1,30}$")
#: what else the settings page can fix for a screen; "" (or missing) leaves it to the screen
OPTIONS: dict[str, tuple[str, ...]] = {
    "crt": ("on", "off"),
    "shape": ("4:3", "fill"),
    "tv": ("on", "off"),
    "music": ("on", "off"),
    "style": ("jazz", "bossa", "synth", "ambient", "chip"),
    "alarm_days": ("every day", "weekdays", "weekends"),
}
ALARM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")  # when the alarm clock powers the screen on
MAX_SCREENS = 30


class Screens:
    def __init__(self, data: Path) -> None:
        self.file = data / "settings.json"
        self.screens: dict[str, dict[str, Any]] = self._read().get("screens") or {}
        self.seen: dict[str, str] = {}  # name -> ISO time, this run only

    def _read(self) -> dict[str, Any]:
        return settings.read(self.file)

    def _save(self) -> None:
        settings.update(self.file, screens=self.screens)

    def check_in(self, name: str, kiosk: bool) -> dict[str, Any]:
        """What a screen shows; a new one starts as its address asks (``?kiosk=1``: nothing)."""
        name = name.strip().lower()
        if not NAME.match(name):
            name = "default"
        if name not in self.screens and len(self.screens) < MAX_SCREENS:
            self.screens[name] = {"remote": not kiosk, "controls": not kiosk}
            self._save()
        self.seen[name] = datetime.now(UTC).isoformat()
        return self.screens.get(name, {"remote": not kiosk, "controls": not kiosk})

    def set(self, name: str, remote: bool, controls: bool, options: dict[str, str] | None = None) -> None:
        if name in self.screens:
            s: dict[str, Any] = {"remote": remote, "controls": controls}
            for k, allowed in OPTIONS.items():
                if (v := (options or {}).get(k, "")) in allowed:
                    s[k] = v
            if ALARM.match(alarm := (options or {}).get("alarm", "")):
                s["alarm"] = alarm
            self.screens[name] = s
            self._save()

    def forget(self, name: str) -> None:
        if self.screens.pop(name, None) is not None:
            self.seen.pop(name, None)
            self._save()
