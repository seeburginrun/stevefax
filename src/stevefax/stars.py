"""Horoscopes for page 470, written by stevefax itself: no feed, no API, nothing to set up.

Each sign's reading is put together from the phrases below, picked by a hash of the date and
the sign, so everyone sees the same reading all day and a new one tomorrow. They're for fun,
as teletext's were.
"""

import hashlib
import random
from dataclasses import dataclass
from datetime import date

SIGNS = [  # name, first day (month, day), last day
    ("Aries", (3, 21), (4, 19)),
    ("Taurus", (4, 20), (5, 20)),
    ("Gemini", (5, 21), (6, 20)),
    ("Cancer", (6, 21), (7, 22)),
    ("Leo", (7, 23), (8, 22)),
    ("Virgo", (8, 23), (9, 22)),
    ("Libra", (9, 23), (10, 22)),
    ("Scorpio", (10, 23), (11, 21)),
    ("Sagittarius", (11, 22), (12, 21)),
    ("Capricorn", (12, 22), (1, 19)),
    ("Aquarius", (1, 20), (2, 18)),
    ("Pisces", (2, 19), (3, 20)),
]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
TOPICS = ["money", "home", "work", "friends", "family", "travel", "romance", "health", "hobbies", "the garden"]
OPENINGS = [
    "With the Moon passing through your sector of {topic}, small things matter more than usual.",
    "Mercury is having a busy week, and {topic} is where you'll feel it most.",
    "Venus smiles on {topic} today, though she keeps the details to herself.",
    "Mars is restless in your chart, so expect {topic} to move faster than you planned.",
    "Jupiter widens your view of {topic}. Something you dismissed looks different now.",
    "Saturn asks for patience with {topic}. The slow route is the right one.",
    "A quiet spell in your chart gives you room to sort out {topic}.",
    "The stars line up neatly over {topic}, which makes a pleasant change.",
    "A new Moon brings a fresh start to {topic}, if you want one.",
    "The planets disagree about {topic}, so you get the casting vote.",
]
MIDDLES = [
    "A message you've been waiting for arrives at an odd hour.",
    "Someone close to you has a better idea than they're letting on.",
    "An old plan comes back round, and this time it fits.",
    "You'll find what you lost in the last place you look, as ever.",
    "A conversation over a cup of tea settles more than you expect.",
    "Say yes to the invitation you were about to turn down.",
    "Money spent on something useful pays you back twice.",
    "A friend's mistake turns into your lucky break.",
    "Leave the difficult email until after lunch.",
    "A short walk clears up a long-running puzzle.",
    "The person who seems the busiest has the most time for you.",
    "An unexpected delay saves you from a worse one.",
]
ADVICE = [
    "Trust your first answer.",
    "Write it down before you forget it.",
    "Let someone else choose for once.",
    "Finish one thing before you start another.",
    "Keep the weekend free.",
    "Check the small print twice.",
    "Ring rather than text.",
    "Go to bed early: tomorrow needs you.",
    "Tidy one drawer and see how much better you feel.",
    "Don't lend the thing you'll need back on Friday.",
]
COLOURS = {
    "Red": "r",
    "Green": "g",
    "Yellow": "y",
    "Magenta": "m",
    "Cyan": "c",
    "White": "w",
}  # blue: unreadable on black


@dataclass
class Reading:
    sign: str
    dates: str  # "21 Mar to 19 Apr"
    text: str
    number: int
    colour: str  # its name
    stars: int  # 1 to 5


def dates(first: tuple[int, int], last: tuple[int, int]) -> str:
    return f"{first[1]} {MONTHS[first[0] - 1]} to {last[1]} {MONTHS[last[0] - 1]}"


def reading(sign: int, day: date) -> Reading:
    """The day's reading for ``SIGNS[sign]``: the same all day, everywhere."""
    name, first, last = SIGNS[sign]
    seed = int.from_bytes(hashlib.sha256(f"{day.isoformat()}:{name}".encode()).digest()[:8], "big")
    pick = random.Random(seed)  # noqa: S311  # fun, not security
    words = " ".join(
        [pick.choice(OPENINGS).format(topic=pick.choice(TOPICS)), pick.choice(MIDDLES), pick.choice(ADVICE)]
    )
    return Reading(name, dates(first, last), words, pick.randint(1, 49), pick.choice(list(COLOURS)), pick.randint(1, 5))
