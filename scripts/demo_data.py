"""Write a data folder of made-up news about long-promised things and two made-up TV channels,
for screenshots that show no real news, listings, places or devices.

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
    ("Flying cars cleared for take-off, pending flying", "Regulators say the cars only need to leave the ground."),
    ("Paperless office expected by Friday, printer disagrees", "Staff were asked to print the announcement."),
    ("Hyperloop opens first metre of track", "Passengers praised the journey as short."),
    ("Moon base 'ready by 2030', for sixth decade running", "Planners say the car park is nearly finished."),
    ("Year of the Linux desktop declared, again",
     "Supporters say this time is different. A spokesperson was unable to find the printer driver."),
    ("Jetpacks for commuters delayed until next decade", "Makers blame the weather, the law and gravity."),
    ("Smart home finally understands the light switch", "Owners report the switch still works better."),
    ("Teleporter trial paused after test sandwich goes missing", "Scientists say the sandwich is probably fine."),
]  # fmt: skip
WORLD = [
    ("Space elevator granted planning permission for ground floor", "Upper floors are subject to a further survey."),
    ("Robot butlers to arrive with next year's hoverboards", "Both are expected on the same lorry."),
    ("Four-hour working week promised by 1970 now due 'shortly'", "Economists blame the meetings about it."),
]
SPORT = [
    ("Robot referee promised for next season", "The robot asked for more time to study the offside rule."),
    ("Jetpack racing league postpones its first season", "Organisers are still looking for a jetpack."),
]
TECH = [
    ("Full self-driving 'two weeks away', says company", "The company has said this every two weeks since 2016."),
    ("Smart fridge orders milk from 1987", "The delivery is running late."),
    ("Duke Nukem Forever 2 enters development, due 2041", "Fans are urged not to hold their breath, or anything else."),
]
FEEDS = [("News", 101, NEWS), ("World", 140, WORLD), ("Sport", 301, SPORT), ("Technology", 501, TECH)]
FAKE_ONE = [
    "Half-Life 3: The Making Of (Part 1 of 3)", "Tomorrow's World: Jetpacks", "Fusion Power Hour",
    "Grand Designs: The Hyperloop Station", "News and Weather", "Moon Base Live",
    "The Paperless Office", "Flying Cars Uncovered", "Teleporters: What Went Wrong",
    "Late Film: The Vapourware Strikes Back", "Teletext Classics", "Closedown",
]  # fmt: skip
FAKE_TWO = ["Quiz Night: Vapourware Special", "Gardening with Robots", "Old Teletext Pages", "News"] * 3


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
        "channels": {"Fake One": schedule(FAKE_ONE, start), "Fake Two": schedule(FAKE_TWO, start)},
        "names": ["Fake One", "Fake Two"],
        "fetched": now.isoformat(),  # fresh, so stevefax doesn't fetch the real guide for 3 hours
    }
    settings = {"tv": {"country": "GB", "channels": ["Fake One", "Fake Two"]}}
    for name, data in (("feeds.json", feeds), ("cache.json", cache), ("tv.json", guide), ("settings.json", settings)):
        (folder / name).write_text(json.dumps(data, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python scripts/demo_data.py <folder>")
    write(Path(sys.argv[1]))
    print(f"wrote made-up data to {sys.argv[1]}")
