"""Teletext block graphics: pixel art drawn with sextant characters.

A teletext graphics cell is 2 pixels wide and 3 high. Unicode's sextants (U+1FB00 onwards, plus
three older block characters) give every one of the 64 shapes, and the Bedstead font draws them
as the real thing did. Art is a list of strings, ``#`` for a lit pixel.
"""

from collections import Counter

from PIL import Image, ImageEnhance, ImageOps

FULL, LEFT, RIGHT = "█", "▌", "▐"


def cell(bits: int) -> str:
    """The character for one cell; bit 1 is the top-left pixel, then top-right, middle-left,
    middle-right, bottom-left, bottom-right (32)."""
    if bits == 0:
        return " "
    if bits == 63:
        return FULL
    if bits == 21:
        return LEFT
    if bits == 42:
        return RIGHT
    return chr(0x1FB00 + bits - 1 - (bits > 21) - (bits > 42))


def encode(art: list[str]) -> list[str]:
    """Rows of characters from pixel art (padded out to whole cells)."""
    width = max((len(r) for r in art), default=0)
    width += width % 2
    rows = [r.ljust(width) for r in art]
    rows += [" " * width] * (-len(rows) % 3)
    out = []
    for y in range(0, len(rows), 3):
        line = ""
        for x in range(0, width, 2):
            bits = 0
            for i, (dy, dx) in enumerate(((0, 0), (0, 1), (1, 0), (1, 1), (2, 0), (2, 1))):
                if rows[y + dy][x + dx] != " ":
                    bits |= 1 << i
            line += cell(bits)
        out.append(line)
    return out


# a 5x7 capital alphabet, enough for page titles
FONT = {
    "A": [" ### ", "#   #", "#   #", "#####", "#   #", "#   #", "#   #"],
    "B": ["#### ", "#   #", "#   #", "#### ", "#   #", "#   #", "#### "],
    "C": [" ####", "#    ", "#    ", "#    ", "#    ", "#    ", " ####"],
    "D": ["#### ", "#   #", "#   #", "#   #", "#   #", "#   #", "#### "],
    "E": ["#####", "#    ", "#    ", "#### ", "#    ", "#    ", "#####"],
    "F": ["#####", "#    ", "#    ", "#### ", "#    ", "#    ", "#    "],
    "G": [" ####", "#    ", "#    ", "#  ##", "#   #", "#   #", " ####"],
    "H": ["#   #", "#   #", "#   #", "#####", "#   #", "#   #", "#   #"],
    "I": ["#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "#####"],
    "J": ["  ###", "   # ", "   # ", "   # ", "   # ", "#  # ", " ##  "],
    "M": ["#   #", "## ##", "# # #", "# # #", "#   #", "#   #", "#   #"],
    "Q": [" ### ", "#   #", "#   #", "#   #", "# # #", "#  # ", " ## #"],
    "Z": ["#####", "    #", "   # ", "  #  ", " #   ", "#    ", "#####"],
    "0": [" ### ", "#   #", "#  ##", "# # #", "##  #", "#   #", " ### "],
    "1": ["  #  ", " ##  ", "  #  ", "  #  ", "  #  ", "  #  ", " ### "],
    "2": [" ### ", "#   #", "    #", "   # ", "  #  ", " #   ", "#####"],
    "3": ["#####", "   # ", "  #  ", "   # ", "    #", "#   #", " ### "],
    "4": ["   # ", "  ## ", " # # ", "#  # ", "#####", "   # ", "   # "],
    "5": ["#####", "#    ", "#### ", "    #", "    #", "#   #", " ### "],
    "6": ["  ## ", " #   ", "#    ", "#### ", "#   #", "#   #", " ### "],
    "7": ["#####", "    #", "   # ", "  #  ", " #   ", " #   ", " #   "],
    "8": [" ### ", "#   #", "#   #", " ### ", "#   #", "#   #", " ### "],
    "9": [" ### ", "#   #", "#   #", " ####", "    #", "   # ", " ##  "],
    "-": ["     ", "     ", "     ", "#####", "     ", "     ", "     "],
    "K": ["#   #", "#  # ", "# #  ", "##   ", "# #  ", "#  # ", "#   #"],
    "L": ["#    ", "#    ", "#    ", "#    ", "#    ", "#    ", "#####"],
    "N": ["#   #", "##  #", "# # #", "#  ##", "#   #", "#   #", "#   #"],
    "O": [" ### ", "#   #", "#   #", "#   #", "#   #", "#   #", " ### "],
    "P": ["#### ", "#   #", "#   #", "#### ", "#    ", "#    ", "#    "],
    "R": ["#### ", "#   #", "#   #", "#### ", "# #  ", "#  # ", "#   #"],
    "S": [" ####", "#    ", "#    ", " ### ", "    #", "    #", "#### "],
    "T": ["#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "  #  "],
    "U": ["#   #", "#   #", "#   #", "#   #", "#   #", "#   #", " ### "],
    "V": ["#   #", "#   #", "#   #", "#   #", "#   #", " # # ", "  #  "],
    "W": ["#   #", "#   #", "#   #", "# # #", "# # #", "## ##", "#   #"],
    "X": ["#   #", "#   #", " # # ", "  #  ", " # # ", "#   #", "#   #"],
    "Y": ["#   #", "#   #", " # # ", "  #  ", "  #  ", "  #  ", "  #  "],
    " ": ["   "] * 7,
}


def word(text: str) -> list[str]:
    """Pixel art for ``text`` in the 5x7 alphabet, one pixel between letters, a blank row on
    top and bottom so it sits in three cell rows."""
    glyphs = [FONT.get(c, FONT[" "]) for c in text.upper()]
    rows = [" ".join(g[i] for g in glyphs) for i in range(7)]
    blank = " " * len(rows[0])
    return [blank, *rows, blank]


# Steve, who is instantly good at karate, mid flying side-kick. The icon: Y yellow, W white,
# "." the blue band; the headband has a cell row of its own (one foreground colour a cell).
STEVE_ICON = [
    "..........................",
    "..........................",
    "..........................",
    "..........................",
    ".........YYYY.............",
    "........YYYYYY............",
    "WW......WWWWWW............",
    ".WWWWWWWWWWWWW............",
    "...WW...WWWWWW............",
    "........YYYYYY............",
    ".........YYYY.............",
    "..........YY..............",
    "......YYYYYYYYYY..........",
    ".....YY..YYYY..YY.........",
    "....YY...YYYY...YY........",
    "...YY....YYYY....YYY......",
    ".........YYYY.............",
    ".........YYYYY............",
    "..........YYYYYYYYYYYYYYY.",
    ".........YYY.YYYYYYYYYYYY.",
    "........YY................",
    ".......YY.................",
    "......YY..................",
    ".....YY...................",
    "....YYYY..................",
    "..........................",
    "..........................",
]
# and small, for the index page's logo band: 12 x 9 pixels (6 cells by 3 rows)
STEVE = [
    "    ##      ",
    "#######     ",
    "    ##      ",
    "  ######    ",
    " #  ##  #   ",
    "    ########",
    "   ##       ",
    "  #         ",
    " ##         ",
]

# weather pictures, 12 x 9 pixels (6 cells by 3 rows)
ICONS = {
    "sun": [
        "  #  ##  #  ",
        "   ######   ",
        "  ########  ",
        "############",
        "  ########  ",
        "  ########  ",
        "   ######   ",
        "  #  ##  #  ",
        "            ",
    ],
    "cloud": [
        "            ",
        "    ####    ",
        "  ########  ",
        " ########## ",
        "############",
        "############",
        " ########## ",
        "            ",
        "            ",
    ],
    "rain": [
        "    ####    ",
        "  ########  ",
        "############",
        "############",
        " ########## ",
        "            ",
        " #  #  #  # ",
        "#  #  #  #  ",
        "            ",
    ],
    "snow": [
        "    ####    ",
        "  ########  ",
        "############",
        "############",
        " ########## ",
        "            ",
        " #   #   #  ",
        "   #   #   #",
        " #   #   #  ",
    ],
    "storm": [
        "    ####    ",
        "  ########  ",
        "############",
        "############",
        " ########## ",
        "     ##     ",
        "    ##      ",
        "     ##     ",
        "    #       ",
    ],
    "moon": [
        "     ####   ",
        "   ####     ",
        "  ####      ",
        "  ###       ",
        "  ###       ",
        "  ####      ",
        "   ####     ",
        "     ####   ",
        "            ",
    ],
    "fog": [
        "            ",
        "############",
        "            ",
        " ########## ",
        "            ",
        "############",
        "            ",
        " ########## ",
        "            ",
    ],
    "sunny-cloud": [
        " #  #       ",
        "  ####      ",
        "#######     ",
        "  #### #### ",
        " # ######## ",
        "  ##########",
        "  ##########",
        "   ######## ",
        "            ",
    ],
}


# the teletext eight, for turning pictures into block graphics
COLOURS = {"k": (0, 0, 0), "r": (255, 0, 0), "g": (0, 255, 0), "y": (255, 255, 0),
           "b": (0, 0, 255), "m": (255, 0, 255), "c": (0, 255, 255), "w": (255, 255, 255)}  # fmt: skip


def picture(img: Image.Image, cols: int, rows: int) -> list[list[dict[str, str]]]:
    """A picture as ``rows`` rows of ``cols`` block-graphic cells: cropped to fit, snapped to the
    eight colours with dithering, then each cell drawn in its two commonest colours. (A real set
    could change colour only a few times a row; one pair a cell keeps posters recognisable.)"""
    names = list(COLOURS)
    img = ImageOps.fit(img.convert("RGB"), (cols * 2, rows * 3), Image.Resampling.LANCZOS)
    img = ImageEnhance.Contrast(ImageEnhance.Color(img).enhance(1.6)).enhance(1.2)
    pal = Image.new("P", (1, 1))
    pal.putpalette([v for c in COLOURS.values() for v in c] * 32)
    q = img.quantize(palette=pal, dither=Image.Dither.FLOYDSTEINBERG)
    px = q.load()
    assert px is not None

    def dist(a: int, b: int) -> int:
        return sum((x - y) ** 2 for x, y in zip(COLOURS[names[a]], COLOURS[names[b]], strict=True))

    out = []
    for cy in range(rows):
        row: list[dict[str, str]] = []
        for cx in range(cols):
            idx = [int(px[cx * 2 + dx, cy * 3 + dy]) % 8 for dy in range(3) for dx in range(2)]
            common = Counter(idx).most_common(2)
            bg, fg = common[0][0], common[-1][0]
            bits = 0
            for i, v in enumerate(idx):
                if v != bg and (v == fg or dist(v, fg) <= dist(v, bg)):
                    bits |= 1 << i
            c = {"t": cell(bits), "fg": names[fg], "bg": names[bg]}
            if row and row[-1]["fg"] == c["fg"] and row[-1]["bg"] == c["bg"]:
                row[-1]["t"] += c["t"]
            else:
                row.append(c)
        out.append(row)
    return out
