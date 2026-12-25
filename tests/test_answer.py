import json

import pytest

from cookbook import config
from cookbook.config import UNKNOWN_MESSAGES
from cookbook.models import Chunk
from cookbook.rag.answer import answer
from cookbook.rag.retrieve import retrieve


class FakeLLM:
    def __init__(self, reply="", fail=False):
        self.reply, self.fail, self.calls = reply, fail, []

    def complete(self, system, user):
        if self.fail:
            raise AssertionError("LLM must not be called")
        self.calls.append((system, user))
        return self.reply


HITS = [
    (Chunk("dal:step:2", "dal", "step", 2, "Dal Tadka - step 2: Pressure cook the dal for 3 whistles."), 0.8),
    (Chunk("dal:ingredients", "dal", "ingredients", 0, "Dal Tadka - ingredients: 1 cup toor dal; salt"), 0.6),
]


def test_no_hits_returns_unknown_without_calling_llm():
    result = answer("how to make pizza", [], "en", FakeLLM(fail=True))
    assert result.known is False
    assert result.text == UNKNOWN_MESSAGES["en"]


def test_llm_unknown_marker_with_extra_text_is_unknown():
    result = answer("how much?", HITS, "en", FakeLLM("UNKNOWN - maybe 2 tsp"))
    assert result.known is False and result.text == UNKNOWN_MESSAGES["en"]


def test_answer_without_citations_is_unknown():
    reply = json.dumps({"answer": "Cook for 3 whistles.", "chunk_ids": []})
    result = answer("how long?", HITS, "en", FakeLLM(reply))
    assert result.known is False and result.chunk_ids == []


def test_answer_with_valid_citation_is_known():
    reply = json.dumps({"answer": "Cook it for 3 whistles.", "chunk_ids": ["dal:step:2"]})
    llm = FakeLLM(reply)
    result = answer("how long to cook dal?", HITS, "en", llm)
    assert result.known is True
    assert result.text == "Cook it for 3 whistles."
    assert result.chunk_ids == ["dal:step:2"]
    system, user = llm.calls[0]
    assert "dal:step:2" in user and "how long to cook dal?" in user and "English" in system


def test_citation_of_unretrieved_chunk_is_unknown():
    reply = json.dumps({"answer": "Use 2 tsp.", "chunk_ids": ["other:step:1"]})
    assert answer("q", HITS, "en", FakeLLM(reply)).known is False


def test_json_wrapped_in_code_fence_is_accepted():
    reply = "```json\n" + json.dumps({"answer": "3 whistles.", "chunk_ids": ["dal:step:2"]}) + "\n```"
    assert answer("q", HITS, "en", FakeLLM(reply)).known is True


@pytest.mark.parametrize("reply", ["not json at all", "{broken", '{"answer": 5, "chunk_ids": ["dal:step:2"]}', ""])
def test_malformed_replies_are_unknown(reply):
    assert answer("q", HITS, "en", FakeLLM(reply)).known is False


def test_unknown_message_follows_language():
    assert answer("q", [], "hi", FakeLLM(fail=True)).text == UNKNOWN_MESSAGES["hi"]
    assert answer("q", [], "mr", FakeLLM(fail=True)).text == UNKNOWN_MESSAGES["mr"]


def test_retrieve_drops_hits_below_min_score(monkeypatch):
    class Store:
        def search(self, query, k=5, recipe_id=None):
            return [(HITS[0][0], 0.9), (HITS[1][0], 0.2)]

        def get_recipe(self, rid):
            return None

    monkeypatch.setattr(config, "MIN_SCORE", 0.35)
    result = retrieve(Store(), "q")
    assert [c.id for c, _ in result] == ["dal:step:2"]


def test_retrieve_adds_ingredients_and_preconditions_of_matched_recipe(monkeypatch):
    from cookbook.models import Recipe

    recipe = Recipe(id="dal", title="Dal", source_url="u", preconditions=["Serves: 4"],
                    ingredients=["1 cup dal"], steps=["Cook."])

    class Store:
        def search(self, query, k=5, recipe_id=None):
            return [(HITS[0][0], 0.9)]  # only a step matched

        def get_recipe(self, rid):
            return recipe

    monkeypatch.setattr(config, "MIN_SCORE", 0.35)
    kinds = sorted(c.kind for c, _ in retrieve(Store(), "q"))
    assert kinds == ["ingredients", "preconditions", "step"]


def test_prompt_allows_scaling_and_substitutes_the_recipe_names():
    llm = FakeLLM(json.dumps({"answer": "x", "chunk_ids": ["dal:step:2"]}))
    answer("q", HITS, "en", llm)
    system = llm.calls[0][0]
    assert "in proportion" in system
    assert "names an alternative" in system and "Never suggest a substitute that the context does not name" in system
