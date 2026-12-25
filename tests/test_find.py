from cookbook.ingest.parse import recipe_id_for_url
from cookbook.ingest.targets import TARGET_RECIPES
from cookbook.rag.find import choose_recipe, find_recipe_candidates
from tests.conftest import ScriptedLLM


def rid(name):
    return recipe_id_for_url(next(t.url for t in TARGET_RECIPES if t.name == name))


def names(result):
    return [name for _, name in result]


def test_named_dish_is_found_directly(store):
    assert names(find_recipe_candidates(store, "how do I make dal tadka")) == ["Dal Tadka"]


def test_alias_is_found(store):
    assert names(find_recipe_candidates(store, "I want carrot halwa")) == ["Gajar Halwa"]


def test_longer_name_beats_shorter_one_inside_it(store):
    assert names(find_recipe_candidates(store, "how to make jeera rice")) == ["Jeera Rice"]
    assert names(find_recipe_candidates(store, "how do I make rice")) == ["Rice"]


def test_two_named_dishes_are_both_offered(store):
    assert names(find_recipe_candidates(store, "jeera rice and dal tadka")) == ["Jeera Rice", "Dal Tadka"]


def test_unknown_dish_returns_nothing(store):
    assert find_recipe_candidates(store, "chicken biryani") == []


def test_loose_word_offers_close_semantic_matches(store):
    # "dal" alone is not a name; both dal recipes score about the same.
    assert set(names(find_recipe_candidates(store, "dal boil"))) == {"Tur Dal Fry", "Dal Tadka"}


def test_choose_by_ordinal_digit_or_name(store):
    cands = [(rid("Tur Dal Fry"), "Tur Dal Fry"), (rid("Dal Tadka"), "Dal Tadka")]
    llm = ScriptedLLM()
    assert choose_recipe(cands, "the second one", llm) == rid("Dal Tadka")
    assert choose_recipe(cands, "1", llm) == rid("Tur Dal Fry")
    assert choose_recipe(cands, "dal tadka please", llm) == rid("Dal Tadka")
    assert llm.calls == []


def test_choose_falls_back_to_llm_then_none(store):
    cands = [(rid("Tur Dal Fry"), "Tur Dal Fry"), (rid("Dal Tadka"), "Dal Tadka")]
    assert choose_recipe(cands, "the spicy one", ScriptedLLM(choose="2")) == rid("Dal Tadka")
    assert choose_recipe(cands, "hmm", ScriptedLLM(choose="NONE")) is None
    assert choose_recipe(cands, "hmm", ScriptedLLM(choose="7")) is None


def test_common_mishearings_still_find_the_right_dish(store):
    assert names(find_recipe_candidates(store, "how do I make jira rice")) == ["Jeera Rice"]
    assert names(find_recipe_candidates(store, "dal tarka please")) == ["Dal Tadka"]


def test_a_similar_looking_dish_we_do_not_have_is_rejected_by_the_verifier(store, monkeypatch):
    from cookbook import config
    from tests.conftest import ScriptedLLM
    monkeypatch.setattr(config, "FIND_MIN_SCORE", 0.0)
    assert find_recipe_candidates(store, "palak paneer", verifier=ScriptedLLM(verify="NONE")) == []


def test_the_verifier_keeps_only_the_dishes_it_confirms(store, monkeypatch):
    from cookbook import config
    from tests.conftest import ScriptedLLM
    monkeypatch.setattr(config, "FIND_MIN_SCORE", 0.0)
    monkeypatch.setattr(config, "FIND_CLOSE_DELTA", 1.0)
    everything = find_recipe_candidates(store, "dal")
    kept = find_recipe_candidates(store, "dal", verifier=ScriptedLLM(verify="1"))
    assert len(everything) > 1 and kept == everything[:1]


def test_a_name_inside_a_different_dish_is_rejected_by_the_verifier(store):
    from tests.conftest import ScriptedLLM
    assert find_recipe_candidates(store, "fried rice", verifier=ScriptedLLM(verify="NONE")) == []
    assert [n for _, n in find_recipe_candidates(store, "jeera rice", verifier=ScriptedLLM())] == ["Jeera Rice"]
