"""Write a data folder of made-up vapourware news and a made-up TV channel, for screenshots that
show no real news, listings, places or devices.

    uv run python scripts/demo_data.py demo
    STEVEFAX_DATA=demo uv run stevefax

Then open http://localhost:8750/#100 and http://localhost:8750/?crt=1#601. The feed addresses
point nowhere, so stevefax keeps showing these stories. The screenshots in docs/ also set the
browser's clock to 1 April 2027, so they don't show when they were taken.
"""

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

NEWS = [
    ("Half-Life 3 announced for release 'when it's ready'",
     "The studio confirmed the game exists, then declined to confirm that it exists."),
    ("Fusion power still 20 years away, for 70th year running",
     "Scientists say the breakthrough is close, as they have said every year since 1955."),
    ("Year of the Linux desktop declared, again",
     "Supporters say this time is different. A spokesperson was unable to find the printer driver."),
    ("Duke Nukem Forever 2 enters development, due 2041", "Fans are urged not to hold their breath, or anything else."),
    ("Star Citizen reaches beta, developers 'cautiously surprised'",
     "The roadmap now includes a roadmap for the roadmap."),
    ("Elder Scrolls VI trailer shows the same mountain again", "Viewers counted 14 new rocks and one cloud."),
    ("Hyperloop opens first metre of track", "Passengers praised the journey as short."),
    ("Jetpacks for commuters delayed until next decade", "Makers blame the weather, the law and gravity."),
    ("Team Fortress 3 spotted in a dream", "The dream has since been patched."),
    ("Flying cars cleared for take-off, pending flying", "Regulators say the cars only need to leave the ground."),
]  # fmt: skip
WORLD = [
    ("Portal 3 rumoured by man who saw a cake", "The cake was not available for comment."),
    ("Beyond Good & Evil 2 enters its third decade", "The team say it is coming along nicely."),
    ("Hoverboards finally hover, briefly", "Tests ended in a hedge."),
]
SPORT = [
    ("Robot referee promised for next season", "The robot asked for more time to study the offside rule."),
    ("Esports league to play Half-Life 3 when it ships", "Fixtures are pencilled in for no earlier than ever."),
]
TECH = [
    ("Full self-driving 'two weeks away', says company", "The company has said this every two weeks since 2016."),
    ("Smart fridge orders milk from 1987", "The delivery is running late."),
    ("Floppy disk sales up 0.01 per cent", "Analysts call it a renaissance."),
]
FEEDS = [("News", 101, NEWS), ("World", 140, WORLD), ("Sport", 301, SPORT), ("Technology", 501, TECH)]
VAPOUR_ONE = [
    "Half-Life 3: The Making Of (Part 1 of 3)", "Tomorrow's World: Jetpacks", "Fusion Power Hour",
    "Grand Designs: The Hyperloop Station", "News and Weather", "Star Citizen Live: Beta Night",
    "The Year of the Linux Desktop", "Flying Cars Uncovered", "Duke Nukem Forever: Still Waiting",
    "Late Film: The Vapourware Strikes Back", "Teletext Classics", "Closedown",
]  # fmt: skip
VAPOUR_TWO = ["Quiz Night: Vapourware Special", "Gardening with Robots", "Old Teletext Pages", "News"] * 3


def address(name: str) -> str:
    return f"http://127.0.0.1:9/{name.lower()}.xml"  # nothing listens on port 9, so fetches fail fast


def schedule(titles: list[str], start: datetime) -> list[dict[str, str]]:
    """One hour per show, from ``start``."""
    return [
        {"start": (start + timedelta(hours=i)).isoformat(), "stop": (start + timedelta(hours=i + 1)).isoformat(),
         "title": title, "desc": ""}
        for i, title in enumerate(titles)
    ]  # fmt: skip


def write(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    feeds = [{"name": name, "url": address(name), "page": page} for name, page, _ in FEEDS]
    cache = {
        address(name): {
            "fetched": now.isoformat(),
            "stories": [
                {"title": t, "summary": s, "link": "", "published": (now - timedelta(minutes=17 * i + 5)).isoformat()}
                for i, (t, s) in enumerate(stories)
            ],
        }
        for name, _, stories in FEEDS
    }
    start = now.replace(minute=0) - timedelta(minutes=30)  # the first show is on now
    guide = {
        "channels": {"Vapour One": schedule(VAPOUR_ONE, start), "Vapour Two": schedule(VAPOUR_TWO, start)},
        "names": ["Vapour One", "Vapour Two"],
        "fetched": now.isoformat(),  # fresh, so stevefax doesn't fetch the real guide for 3 hours
    }
    settings = {"tv": {"country": "GB", "channels": ["Vapour One", "Vapour Two"]}}
    for name, data in (("feeds.json", feeds), ("cache.json", cache), ("tv.json", guide), ("settings.json", settings)):
        (folder / name).write_text(json.dumps(data, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python scripts/demo_data.py <folder>")
    write(Path(sys.argv[1]))
    print(f"wrote made-up data to {sys.argv[1]}")
