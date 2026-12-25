from cookbook.assistant import DIDNT_CATCH, Assistant
from cookbook.config import UNKNOWN_MESSAGES
from tests.conftest import ScriptedLLM


def test_empty_text_asks_to_repeat_and_does_not_search(store):
    a = Assistant(store, ScriptedLLM())
    for text in ("", "   ", None):
        r = a.handle("s", text)
        assert r.text == DIDNT_CATCH and r.kind == "repeat_request"
    assert store.search_calls == 0


def test_find_recipe_single_match_speaks_preconditions_first_then_ingredients_then_step_1_on_next(store):
    a = Assistant(store, ScriptedLLM(classify="FIND"))
    r = a.handle("s", "how do I make jeera rice")
    assert "Jeera Rice" in r.text and "Prep time: 10 minutes" in r.text
    assert (r.stage, r.step) == ("preconditions", 0)
    r = a.handle("s", "next")
    assert r.text.startswith("You will need") and r.stage == "ingredients"
    r = a.handle("s", "next")
    assert r.text == "Step 1: Rinse rice." and (r.stage, r.step) == ("steps", 1)


def test_recipe_without_preconditions_says_no_special_preparation(store):
    r = Assistant(store, ScriptedLLM(classify="FIND")).handle("s", "tur dal fry please")
    assert "No special preparation needed." in r.text


def test_find_recipe_multiple_matches_asks_which_one_then_resolves(store):
    a = Assistant(store, ScriptedLLM(classify="FIND"))
    r = a.handle("s", "jeera rice and dal tadka")
    assert r.kind == "ask_which" and "Jeera Rice or Dal Tadka" in r.text
    r = a.handle("s", "the second one")
    assert "Dal Tadka" in r.text and r.recipe == "Dal Tadka"
    assert a.handle("s", "next").text.startswith("You will need")


def test_unclear_choice_asks_again(store):
    a = Assistant(store, ScriptedLLM(classify="FIND", choose="NONE"))
    a.handle("s", "jeera rice and dal tadka")
    r = a.handle("s", "hmm not sure")
    assert r.kind == "ask_which"


def test_next_command_uses_stored_steps_not_llm_answer(store):
    llm = ScriptedLLM(classify="FIND")
    a = Assistant(store, llm)
    a.handle("s", "dal tadka")
    before = len(llm.calls)
    a.handle("s", "next")
    a.handle("s", "next")
    r = a.handle("s", "next")
    assert r.text == "Step 2: Make tadka." or r.text == "Step 1: Boil dal." or r.text.startswith("Step")
    assert len(llm.calls) == before  # navigation phrases never call the model


def test_navigation_without_recipe_asks_which_recipe(store):
    r = Assistant(store, ScriptedLLM()).handle("s", "next")
    assert r.known is False and "which recipe" in r.text.lower()


def test_unknown_dish_says_dont_know_and_lists_what_it_has(store):
    r = Assistant(store, ScriptedLLM(classify="FIND")).handle("s", "how do I make chicken biryani")
    assert r.kind == "not_found" and r.known is False
    assert r.text.startswith(UNKNOWN_MESSAGES["en"])
    assert "Dal Tadka" in r.text and "Jeera Rice" in r.text


def test_question_outside_recipes_returns_known_false_with_fixed_message(store):
    a = Assistant(store, ScriptedLLM(classify="QUESTION", unknown=True))
    r = a.handle("s", "what is the weather today")
    assert r.known is False and r.text == UNKNOWN_MESSAGES["en"]


def test_question_while_cooking_is_limited_to_current_recipe(store):
    llm = ScriptedLLM(classify="FIND")
    a = Assistant(store, llm)
    a.handle("s", "gajar halwa")
    llm.classify_reply = "QUESTION"
    r = a.handle("s", "sugar amount")
    assert r.known is True and r.kind == "answer" and r.recipe == "Gajar Halwa"


def test_sessions_are_independent(store):
    a = Assistant(store, ScriptedLLM(classify="FIND"))
    a.handle("one", "dal tadka")
    r = a.handle("two", "next")
    assert r.known is False  # session two has no recipe yet


def test_short_question_while_cooking_sees_the_whole_recipe(store):
    # "whistles" matches no chunk well, but the whole current recipe is given to the model.
    llm = ScriptedLLM(classify="FIND")
    a = Assistant(store, llm)
    a.handle("s", "tur dal fry")
    llm.classify_reply = "QUESTION"
    r = a.handle("s", "how many whistles")
    assert r.known is True and r.recipe == "Tur Dal Fry"


def test_question_falls_back_to_all_recipes_when_current_one_cannot_answer(store):
    class PickyLLM(ScriptedLLM):
        def complete(self, system, user):
            if "Gajar Halwa" in user and "[" in user and "Recipe context" in user and "Jeera" not in user:
                return "UNKNOWN"
            return super().complete(system, user)

    llm = PickyLLM(classify="FIND")
    a = Assistant(store, llm)
    a.handle("s", "gajar halwa")
    llm.classify_reply = "QUESTION"
    r = a.handle("s", "jeera rice cumin")
    assert r.known is True


def test_model_trouble_gives_a_friendly_reply_not_a_crash(store):
    from cookbook.llm import LLMError

    class Broken:
        def complete(self, system, user):
            raise LLMError("rate limited")

    r = Assistant(store, Broken()).handle("s", "how much salt do I need")
    assert r.kind == "error" and r.known is False and "try again" in r.text


def test_current_dish_is_told_to_the_classifier(store):
    seen = []

    class Spy(ScriptedLLM):
        def complete(self, system, user):
            if system.startswith("Decide"):
                seen.append(user)
            return super().complete(system, user)

    a = Assistant(store, Spy(classify="FIND"))
    a.handle("s", "dal tadka")
    a.handle("s", "how hot should the pan be")
    assert any("currently cooking: Dal Tadka" in u for u in seen)


def test_light_model_does_the_quick_calls(store):
    main, light = ScriptedLLM(), ScriptedLLM(classify="FIND")
    Assistant(store, main, light_llm=light).handle("s", "something yummy")
    assert light.calls and not main.calls


def test_loose_dish_request_misread_as_question_still_offers_recipes(store):
    # The small model says QUESTION and the model finds nothing; search offers the two dal recipes.
    a = Assistant(store, ScriptedLLM(classify="QUESTION", unknown=True))
    r = a.handle("s", "dal boil")
    assert r.kind == "ask_which" and "Tur Dal Fry" in r.text and "Dal Tadka" in r.text


def test_naming_a_dish_starts_it_even_if_model_says_question(store):
    r = Assistant(store, ScriptedLLM(classify="QUESTION")).handle("s", "how do I make gajar halwa")
    assert r.kind == "navigate" and r.recipe == "Gajar Halwa"


def test_only_recipe_parts_continue_on_their_own(store):
    a = Assistant(store, ScriptedLLM(classify="FIND"))
    assert a.handle("s", "dal tadka").auto_next is True
    assert a.handle("s", "").auto_next is False  # did not catch that
    assert a.handle("s", "next").auto_next is False  # the only ingredient part: wait before cooking
    assert a.handle("s", "next").auto_next is False  # step 1
