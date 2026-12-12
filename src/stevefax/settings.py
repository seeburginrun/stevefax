"""``settings.json``: one file, one section per part (weather, tv, ha, plex, screens, ...).

Writes go to a temporary file that then replaces the old one, so a crash mid-write leaves the
last good settings. A damaged file is set aside as ``settings.json.bad`` and stevefax starts
with defaults instead of failing.
"""

import json
import logging
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)


def read(file: Path) -> dict[str, Any]:
    """Every section, or {} when the file is missing or damaged."""
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError as e:
        log.warning("%s is damaged (%s): set aside as %s.bad", file.name, type(e).__name__, file.name)
        file.replace(file.with_name(file.name + ".bad"))
        return {}
    return data if isinstance(data, dict) else {}


def update(file: Path, **sections: Any) -> None:
    """Replace the given sections and keep the rest."""
    data = read(file)
    data.update(sections)
    write_json(file, data, indent=1)


def write_json(file: Path, data: Any, indent: int | None = None) -> None:
    """Write ``data`` so that readers only ever see the old file or the whole new one."""
    tmp = file.with_name(file.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=indent), encoding="utf-8")
    tmp.chmod(0o600)  # it holds tokens; docker exec runs with umask 0, which would leave it world-writable
    tmp.replace(file)
