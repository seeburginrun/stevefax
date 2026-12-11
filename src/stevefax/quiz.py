"""Fastext Quiz on page 700: rounds of multiple-choice questions, answered with the four
coloured keys. Questions come from Open Trivia DB (CC BY-SA 4.0), kept in a pool of up to 200
in ``quiz.json``; a few of stevefax's own are used when it can't be reached."""

import json
import logging
import random
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import unquote

import httpx

log = logging.getLogger(__name__)

API = "https://opentdb.com/api.php"
ROUND = 10
POOL = 200
EVERY = timedelta(hours=6)


@dataclass
class Question:
    q: str
    right: str
    wrong: list[str]
    category: str = ""


OWN = [  # stevefax's own, for when Open Trivia DB is out of reach
    Question("Which planet is known as the Red Planet?", "Mars", ["Venus", "Jupiter", "Mercury"], "Science"),  # noqa: E501
    Question("How many sides does a hexagon have?", "6", ["5", "7", "8"], "Maths"),
    Question("What is the capital of Australia?", "Canberra", ["Sydney", "Melbourne", "Perth"], "Geography"),  # noqa: E501
    Question(
        "Which gas do plants take in from the air?", "Carbon dioxide", ["Oxygen", "Nitrogen", "Helium"], "Science"
    ),  # noqa: E501
    Question("How many minutes are there in a day?", "1,440", ["1,240", "1,400", "2,400"], "Maths"),
    Question(
        "Which ocean lies between Africa and Australia?", "Indian", ["Atlantic", "Pacific", "Arctic"], "Geography"
    ),  # noqa: E501
    Question("What does a barometer measure?", "Air pressure", ["Humidity", "Wind speed", "Rainfall"], "Science"),  # noqa: E501
    Question("Which is the longest river in Africa?", "Nile", ["Congo", "Niger", "Zambezi"], "Geography"),  # noqa: E501
    Question("How many players are on a football team on the pitch?", "11", ["9", "10", "12"], "Sport"),
    Question("What is the chemical symbol for gold?", "Au", ["Ag", "Gd", "Go"], "Science"),  # noqa: E501
    Question("Which instrument has 88 keys?", "Piano", ["Organ", "Accordion", "Harpsichord"], "Music"),
    Question("In which year did the Berlin Wall fall?", "1989", ["1987", "1991", "1985"], "History"),
]


def parse(j: dict) -> list[Question]:
    out = []
    for r in j.get("results", []):
        if r.get("type") != "multiple" or len(r.get("incorrect_answers", [])) != 3:
            continue
        out.append(
            Question(
                unquote(r["question"]),
                unquote(r["correct_answer"]),
                [unquote(a) for a in r["incorrect_answers"]],
                unquote(r.get("category", "")),
            )
        )
    return out


class Quiz:
    def __init__(self, data: Path) -> None:
        self.file = data / "quiz.json"
        self.pool: list[Question] = []
        self.fetched = ""
        if self.file.exists():
            try:
                c = json.loads(self.file.read_text(encoding="utf-8"))
                self.pool, self.fetched = [Question(**q) for q in c["pool"]], c["fetched"]
            except (ValueError, TypeError, KeyError):
                self.pool = []

    async def refresh(self, client: httpx.AsyncClient, now: datetime | None = None) -> None:
        now = now or datetime.now(UTC)
        if self.fetched and now - datetime.fromisoformat(self.fetched) < EVERY and len(self.pool) >= ROUND * 3:
            return
        try:
            r = await client.get(API, params={"amount": 50, "type": "multiple", "encode": "url3986"})
            r.raise_for_status()
            new = parse(r.json())
        except (httpx.HTTPError, ValueError, KeyError) as e:
            log.warning("quiz: %s", type(e).__name__)
            return
        seen = {q.q for q in new}
        self.pool = (new + [q for q in self.pool if q.q not in seen])[:POOL]
        self.fetched = now.isoformat()
        self.file.write_text(
            json.dumps({"pool": [asdict(q) for q in self.pool], "fetched": self.fetched}), encoding="utf-8"
        )

    def round(self, rng: random.Random | None = None) -> list[dict]:
        """A round: each question with its four answers shuffled and the right one's place."""
        rng = rng or random.Random()
        source = self.pool if len(self.pool) >= ROUND else self.pool + OWN
        out = []
        for q in rng.sample(source, min(ROUND, len(source))):
            answers = [q.right, *q.wrong]
            rng.shuffle(answers)
            out.append({"q": q.q, "answers": answers, "right": answers.index(q.right), "category": q.category})
        return out
