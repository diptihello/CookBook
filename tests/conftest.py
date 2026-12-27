import json
import re

import pytest

from cookbook.ingest.chunk import chunk_recipe
from cookbook.ingest.parse import recipe_id_for_url
from cookbook.ingest.targets import TARGET_RECIPES
from cookbook.models import Recipe


def _target(name):
    return next(t for t in TARGET_RECIPES if t.name == name)


def make_recipe(name, ingredients, steps, pre=("Prep time: 10 minutes",)):
    url = _target(name).url
    return Recipe(id=recipe_id_for_url(url), title=f"{name} Recipe", source_url=url,
                  preconditions=list(pre), ingredients=ingredients, steps=steps)


class FakeStore:
    """In-memory stand-in for RecipeStore: scores chunks by shared words."""

    def __init__(self, recipes):
        self.recipes = {r.id: r for r in recipes}
        self.search_calls = 0

    def get_recipe(self, rid):
        return self.recipes.get(rid)

    def list_titles(self):
        return [(r.id, r.title) for r in self.recipes.values()]

    def search(self, query, k=5, recipe_id=None):
        self.search_calls += 1
        words = set(re.findall(r"[a-z]+", query.lower()))
        hits = []
        for r in self.recipes.values():
            if recipe_id and r.id != recipe_id:
                continue
            for c in chunk_recipe(r):
                cw = set(re.findall(r"[a-z]+", c.text.lower()))
                score = len(words & cw) / max(len(words), 1)
                hits.append((c, min(score, 1.0)))
        hits.sort(key=lambda h: h[1], reverse=True)
        return hits[:k]


class ScriptedLLM:
    """Routes by prompt: classification, recipe choice, or grounded answer."""

    def __init__(self, classify="QUESTION", choose="NONE", answer_text="It says so.", unknown=False, verify="ALL",
                 general="UNKNOWN"):
        self.classify_reply, self.choose_reply, self.verify_reply = classify, choose, verify
        self.answer_text, self.unknown = answer_text, unknown
        self.general_reply, self.general_asked = general, []
        self.calls = []

    def complete(self, system, user):
        self.calls.append(system.split("\n")[0][:30])
        if system.startswith("Decide what a home cook wants"):
            return self.classify_reply
        if system.startswith("A cook was asked which"):
            return self.choose_reply
        if system.startswith("A cook asked for something"):
            if self.verify_reply == "ALL":  # confirm every numbered dish in the menu
                return ", ".join(re.findall(r"^(\d+)\.", user, re.M))
            return self.verify_reply
        if system.startswith("You are a kitchen helper"):
            self.general_asked.append(user)
            return self.general_reply
        if self.unknown:
            return "UNKNOWN"
        ids = re.findall(r"^\[([^\]]+)\]", user, re.M)
        return json.dumps({"answer": self.answer_text, "chunk_ids": ids[:1]})


@pytest.fixture
def recipes():
    return [
        make_recipe("Jeera Rice", ["1 cup rice", "1 tsp cumin"], ["Rinse rice.", "Fry cumin.", "Cook rice."]),
        make_recipe("Rice", ["1 cup basmati rice"], ["Rinse.", "Boil."]),
        make_recipe("Tur Dal Fry", ["1 cup toor dal"], ["Boil dal.", "Fry masala."], pre=()),
        make_recipe("Dal Tadka", ["1 cup dal", "ghee"], ["Boil dal.", "Make tadka."]),
        make_recipe("Gajar Halwa", ["500 grams carrot", "0.5 cup sugar"], ["Grate carrot.", "Cook with milk."]),
    ]


@pytest.fixture
def store(recipes):
    return FakeStore(recipes)


@pytest.fixture
def anyio_backend():
    return "asyncio"
