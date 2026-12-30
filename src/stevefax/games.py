"""Button Basher, the games page (471): reviews of games that don't exist, letters and cheats.

stevefax writes it itself, like the horoscopes: no feed and nothing to set up. A hash of the date
picks from the lists below, so everyone reads the same issue all day and a new one tomorrow. The
characters are stevefax's own. Every game is made up.
"""

import hashlib
import random
from dataclasses import dataclass
from datetime import date

GAMES = [
    "Bin Day Manager", "Super Ladder Friends", "Commander Trousers", "Gravy Quest III", "Ghost Bus",
    "Penguin Solicitor", "Extreme Queueing", "Moon Badger", "Turbo Shed", "Wizard's Lunch",
    "Sir Clang and the Missing Spoon", "Roundabout Tycoon", "Haunted Caravan Park", "Kung Fu Librarian",
    "Lost Glove Detective", "Biscuit Commando",
]  # fmt: skip
GENRES = ["platformer", "racing game", "role-playing game", "puzzle game", "flight simulator", "beat 'em up",
          "strategy game", "text adventure"]  # fmt: skip
GOOD = [
    "The jumping feels wonderful, mostly because it was meant to be swimming.",
    "Level four is set inside a trombone. More games should do this.",
    "The loading screen has better jokes than we do, and we are furious.",
    "You can pet every animal, including the submarine.",
    "The music is so good that we left it paused and had our tea.",
    "It has a button just for sighing. We wore ours out.",
]
BAD = [
    "Sadly the final boss is a form you fill in twice.",
    "The camera follows a different, happier character.",
    "Saving your game takes a stamp and a second-class envelope.",
    "The tutorial lasts nine hours and ends with a handshake.",
    "Two-player mode needs two copies, two sofas and a witness.",
    "It crashed when we smiled at it.",
]
VERDICTS = [
    "Buy it, then hide it from yourself.", "Like a warm bath with a goose in it.",
    "Rent it. Return it. Never speak of it.", "The best game we have played since lunch.",
    "Good, if you own a hat.", "We laughed, we cried, we rang the helpline.",
]  # fmt: skip
EDITORIALS = [
    "THE MOTH, our editor, has lived inside this television since 1987 and says games were better when they"
    " were warmer. It then flew at the brightness control.",
    "UNCLE CARTRIDGE has been blowing on things again. The toaster now loads first time, but the cat has"
    " stopped speaking to him.",
    "GRAN PIXEL finished the whole of Gravy Quest in eleven minutes, then did it again without looking, to"
    " make a point about bedtimes.",
    "PROFESSOR LAG has sent in his column for March. We're not sure which March. It warns of a new thing"
    " called colour.",
    "THE MOTH has banned the word 'immersive' after an accident with a fish tank. Reviews resume when the"
    " carpet dries.",
    "UNCLE CARTRIDGE has built a joystick from a real stick. It has no joy in it, but it does have a beetle.",
]
LETTERS = [
    ("Why do my characters walk into walls when I put the pad down?", "Keith, Hull",
     "They miss you. - UNCLE CARTRIDGE"),
    ("Is it true that you can finish Ghost Bus without a ticket?", "Priya, Leeds",
     "Yes, but the inspector remembers. - THE MOTH"),
    ("My brother says he unlocked a secret level in the kettle. Is he lying?", "Amber, Truro",
     "No. Bring tokens. - UNCLE CARTRIDGE"),
    ("When does the sequel to Turbo Shed come out?", "Dev, Cardiff",
     "I've just seen the first one advertised. Looks promising! - PROFESSOR LAG"),
    ("I am 34 and still can't beat my gran at anything.", "Tom, Perth",
     "Good. - GRAN PIXEL"),
    ("What is the best way to clean a joypad?", "Mo, Belfast",
     "Win with it. The dirt leaves out of respect. - GRAN PIXEL"),
]  # fmt: skip
CHEATS = [
    "press UP, UP, LEFT and apologise. You start with 99 lives and a mild sense of guilt.",
    "hold every button at once to play as the shopkeeper. He doesn't want to go outside.",
    "leave the game on overnight. In the morning it will have tidied up.",
    "type HONK at the title screen. All enemies become geese. This isn't easier.",
    "unplug the second pad. Player two becomes a legend, told by villagers.",
    "stand still for ten minutes and the hero writes a letter home.",
]


@dataclass
class Review:
    game: str
    genre: str
    text: str
    verdict: str
    score: int  # out of 100


@dataclass
class Issue:
    editorial: str
    reviews: list[Review]
    letters: list[tuple[str, str, str]]  # letter, from, answer
    cheats: list[tuple[str, str]]  # game, cheat


def issue(day: date) -> Issue:
    """The day's issue: the same all day, everywhere."""
    seed = int.from_bytes(hashlib.sha256(f"{day.isoformat()}:games".encode()).digest()[:8], "big")
    pick = random.Random(seed)  # noqa: S311  # fun, not security
    games = pick.sample(GAMES, 4)
    genres, good, bad, verdicts = (pick.sample(x, 2) for x in (GENRES, GOOD, BAD, VERDICTS))
    reviews = [Review(games[i], genres[i], f"{good[i]} {bad[i]}", verdicts[i], pick.randint(3, 97)) for i in range(2)]
    return Issue(
        pick.choice(EDITORIALS),
        reviews,
        pick.sample(LETTERS, 2),
        list(zip(games[2:], pick.sample(CHEATS, 2), strict=True)),
    )
