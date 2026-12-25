import hashlib
import math
import re

import pytest

chromadb = pytest.importorskip("chromadb")

from cookbook.ingest.chunk import chunk_recipe
from cookbook.ingest.store import RecipeStore
from cookbook.models import Recipe


class FakeEmbedding(chromadb.EmbeddingFunction):
    """Deterministic bag-of-words hashing so tests need no model download."""

    DIM = 128

    def __init__(self):
        pass

    def __call__(self, input):
        out = []
        for text in input:
            vec = [0.0] * self.DIM
            for word in re.findall(r"[a-z]+", text.lower()):
                vec[int(hashlib.md5(word.encode()).hexdigest(), 16) % self.DIM] += 1.0
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out

    @staticmethod
    def name():
        return "fake-hash-embedding"

    def get_config(self):
        return {}

    @staticmethod
    def build_from_config(config):
        return FakeEmbedding()


def _recipe(rid="paneer", title="Paneer Paratha", ing=None, steps=None):
    return Recipe(
        id=rid, title=title, source_url=f"https://x/{rid}",
        preconditions=["Prep time: 10 minutes"],
        ingredients=ing or ["wheat flour", "paneer"],
        steps=steps or ["Knead dough with flour.", "Stuff grated paneer.", "Roast on tawa."],
    )


@pytest.fixture
def store(tmp_path):
    return RecipeStore(str(tmp_path), embedding_function=FakeEmbedding())


def test_store_roundtrip_and_search(store):
    recipe = _recipe()
    store.add(recipe, chunk_recipe(recipe))
    assert store.get_recipe("paneer") == recipe
    other = _recipe("halwa", "Gajar Halwa", ["carrot", "milk", "sugar"], ["Grate carrot.", "Cook with milk."])
    store.add(other, chunk_recipe(other))
    hits = store.search("grated paneer stuffing", k=3)
    assert hits and hits[0][0].recipe_id == "paneer"
    assert 0.0 <= hits[0][1] <= 1.0


def test_store_is_idempotent(store):
    recipe = _recipe()
    chunks = chunk_recipe(recipe)
    store.add(recipe, chunks)
    store.add(recipe, chunks)
    assert len(store.search("paneer paratha", k=50)) == len(chunks)
    assert store.list_titles() == [("paneer", "Paneer Paratha")]


def test_search_on_empty_store_returns_empty(store):
    assert store.search("anything") == []


def test_get_unknown_recipe_returns_none(store):
    assert store.get_recipe("nope") is None


def test_store_survives_reopen(tmp_path):
    first = RecipeStore(str(tmp_path), embedding_function=FakeEmbedding())
    recipe = _recipe()
    first.add(recipe, chunk_recipe(recipe))
    second = RecipeStore(str(tmp_path), embedding_function=FakeEmbedding())
    assert second.get_recipe("paneer") == recipe
    assert second.search("paneer", k=1)


def test_search_can_be_limited_to_one_recipe(store):
    for rid, title, ing in [("paneer", "Paneer Paratha", ["flour", "paneer"]), ("halwa", "Gajar Halwa", ["carrot", "paneer"])]:
        r = _recipe(rid, title, ing)
        store.add(r, chunk_recipe(r))
    hits = store.search("paneer", k=20, recipe_id="halwa")
    assert hits and {c.recipe_id for c, _ in hits} == {"halwa"}
    assert store.search("paneer", recipe_id="missing") == []
