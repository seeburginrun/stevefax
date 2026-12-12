"""The name and icon a household gives its stevefax, set on /settings.

The name replaces "stevefax" on the index page's logo, the header row and the browser tab. The
icon, an uploaded picture, replaces Steve on the logo (as 6 x 3 block-graphic cells) and the tab
icon. Both are optional: stevefax and Steve come back when they're cleared.
"""

import re
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from stevefax import settings
from stevefax.mosaic import picture

DEFAULT = "stevefax"
NAME = re.compile(r"^[A-Za-z0-9 -]{1,11}$")  # what the logo's 5x7 alphabet can draw, in 40 columns
MAX_UPLOAD = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000  # refuse huge images before decoding them
ICON_PX = 512  # the size installed apps ask for


class Brand:
    def __init__(self, data: Path) -> None:
        self.file, self.icon_file = data / "settings.json", data / "icon.png"
        self.name: str = (settings.read(self.file).get("brand") or {}).get("name") or DEFAULT
        self._art: list[list[dict[str, str]]] | None = None

    def set_name(self, name: str) -> str | None:
        """An error, or None. An empty name goes back to stevefax."""
        name = " ".join(name.split()) or DEFAULT
        if not NAME.match(name):
            return "Use up to 11 letters, numbers, spaces or hyphens for the name."
        self.name = name
        settings.update(self.file, brand={"name": name})
        return None

    def set_icon(self, raw: bytes) -> str | None:
        """Keep an uploaded picture as the icon. An error, or None."""
        if len(raw) > MAX_UPLOAD:
            return "The picture is larger than 5 MB."
        try:
            with Image.open(BytesIO(raw)) as img:
                if img.width * img.height > MAX_PIXELS:
                    return "The picture is too large: use one under 40 megapixels."
                icon = ImageOps.fit(img.convert("RGBA"), (ICON_PX, ICON_PX), Image.Resampling.LANCZOS)
        except (OSError, ValueError, Image.DecompressionBombError):
            return "That file isn't a picture stevefax can read: use a PNG, JPEG, GIF or WebP."
        tmp = self.icon_file.with_name("icon.png.tmp")
        icon.save(tmp, "PNG")
        tmp.replace(self.icon_file)
        self._art = None
        return None

    def clear_icon(self) -> None:
        self.icon_file.unlink(missing_ok=True)
        self._art = None

    @property
    def has_icon(self) -> bool:
        return self.icon_file.exists()

    def art(self) -> list[list[dict[str, str]]] | None:
        """The icon in block graphics for the logo band, or None for Steve."""
        if self._art is None and self.has_icon:
            with Image.open(self.icon_file) as img:
                flat = Image.new("RGB", img.size, (0, 0, 255))  # see-through parts show the blue band
                flat.paste(img, mask=img.convert("RGBA").getchannel("A"))
                self._art = picture(flat, 6, 3)
        return self._art
