"""Tonight's meal for page 472, from the meal plan in Mealie: its ingredients and method.

Reads ``GET /api/households/mealplans/today``, then ``GET /api/recipes/{slug}`` for each recipe.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

import httpx

from stevefax.feeds import clean
from stevefax.source import Source

MAX_MEALS = 4


@dataclass
class Meal:
    name: str
    note: str = ""  # an entry without a recipe can carry a line of text
    facts: str = ""  # "Serves 4, 35 minutes"
    ingredients: list[tuple[str, bool]] = field(default_factory=list)  # text, and whether it's a heading
    method: list[tuple[str, bool]] = field(default_factory=list)


def plain(s: Any) -> str:
    """Text the teletext font can draw: no HTML or bold marks, and fractions as 1/2."""
    s = re.sub(r"(?<=\d)(?=[¼-¾⅐-⅞])", " ", clean(str(s or "").replace("**", "")))
    return unicodedata.normalize("NFKC", s).replace("⁄", "/")


def parse(r: dict[str, Any]) -> Meal:
    m = Meal(plain(r.get("name")))
    serves = float(r.get("recipeServings") or 0)
    facts = [f"Serves {serves:g}" if serves else "", plain(r.get("totalTime"))]
    m.facts = ", ".join(f for f in facts if f)
    for i in r.get("recipeIngredient") or []:
        if i.get("title"):
            m.ingredients.append((plain(i["title"]), True))
        if line := plain(i.get("display") or i.get("note")):
            m.ingredients.append((line, False))
    for s in r.get("recipeInstructions") or []:
        if s.get("title"):
            m.method.append((plain(s["title"]), True))
        if line := plain(s.get("text")):
            m.method.append((line, False))
    return m


class Mealie(Source):
    KEY, LABEL = "mealie", "Mealie"

    def forget(self) -> None:
        self.meals = []

    def __init__(self, data: Any) -> None:
        super().__init__(data)
        self.meals: list[Meal] = []

    async def read(self, client: httpx.AsyncClient) -> None:
        headers = {"Authorization": f"Bearer {self.token}"}
        plan = await self.get(client, "/api/households/mealplans/today", headers=headers)
        tonight = [e for e in plan if e.get("entryType") == "dinner"] or plan  # no dinner planned: the day's meals
        meals = []
        for e in tonight[:MAX_MEALS]:
            if slug := (e.get("recipe") or {}).get("slug"):
                meals.append(parse(await self.get(client, f"/api/recipes/{quote(slug, safe='')}", headers=headers)))
            else:
                meals.append(Meal(plain(e.get("title")), note=plain(e.get("text"))))
        self.meals = meals
