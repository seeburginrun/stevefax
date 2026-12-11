"""Draw stevefax's icon (Steve mid-kick, from mosaic.STEVE_ICON) as favicon.svg and icon.png in
the static folder. Run after changing the art: ``uv run python scripts/make_icon.py``."""

from pathlib import Path

from PIL import Image

from stevefax.mosaic import STEVE_ICON

STATIC = Path(__file__).parent.parent / "src" / "stevefax" / "static"
COLOURS = {"Y": "#ff0", "W": "#fff"}
RGB = {".": (0, 0, 255), "Y": (255, 255, 0), "W": (255, 255, 255)}

h, w = len(STEVE_ICON), len(STEVE_ICON[0])
side = max(w, h)
dx, dy = (side - w) / 2, (side - h) / 2
rects = []
for y, row in enumerate(STEVE_ICON):
    x = 0
    while x < w:
        c = row[x]
        run = len(row[x:]) - len(row[x:].lstrip(c))
        if c != ".":
            rects.append(f'<rect x="{x + dx:g}" y="{y + dy:g}" width="{run}" height="1" fill="{COLOURS[c]}"/>')
        x += run
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {side} {side}" shape-rendering="crispEdges">'
       f'<rect width="{side}" height="{side}" fill="#00f"/>' + "".join(rects) + "</svg>\n")  # fmt: skip
(STATIC / "favicon.svg").write_text(svg, encoding="utf-8")

img = Image.new("RGB", (w, h))
for y, row in enumerate(STEVE_ICON):
    for x, c in enumerate(row):
        img.putpixel((x, y), RGB[c])
scale = 512 // side
big = Image.new("RGB", (512, 512), RGB["."])
art = img.resize((w * scale, h * scale), Image.Resampling.NEAREST)
big.paste(art, ((512 - art.width) // 2, (512 - art.height) // 2))
big.save(STATIC / "icon.png", optimize=True)
print("wrote favicon.svg and icon.png")
