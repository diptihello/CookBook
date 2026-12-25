from cookbook.config import MIN_SCORE, UNKNOWN_MESSAGES
from cookbook.models import Chunk, Recipe


def test_unknown_messages_cover_all_languages():
    assert set(UNKNOWN_MESSAGES) == {"en", "hi", "mr"}
    assert UNKNOWN_MESSAGES["en"] == "I don't know. This is not in my recipes."
    assert UNKNOWN_MESSAGES["hi"] == "मुझे नहीं पता, यह मेरी रेसिपी में नहीं है।"
    assert UNKNOWN_MESSAGES["mr"] == "मला माहीत नाही, हे माझ्या रेसिपीमध्ये नाही."


def test_min_score_is_a_fraction():
    assert 0 < MIN_SCORE < 1


def test_recipe_defaults_are_independent_lists():
    a = Recipe(id="a", title="A", source_url="https://x/a")
    b = Recipe(id="b", title="B", source_url="https://x/b")
    a.steps.append("step")
    assert b.steps == []
    assert a.preconditions == [] and a.ingredients == [] and a.tips == []


def test_chunk_fields():
    c = Chunk(id="a:step:1", recipe_id="a", kind="step", order=1, text="Boil water")
    assert c.kind == "step" and c.order == 1
