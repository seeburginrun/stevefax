"""Teletext block graphics: pixel art drawn with sextant characters.

A teletext graphics cell is 2 pixels wide and 3 high. Unicode's sextants (U+1FB00 onwards, plus
three older block characters) give every one of the 64 shapes, and the Bedstead font draws them
as the real thing did. Art is a list of strings, ``#`` for a lit pixel.
"""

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
