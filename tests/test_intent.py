import time

import pytest

from cookbook.intent import classify
from cookbook.session import Session


class FakeLLM:
    def __init__(self, reply="QUESTION"):
        self.reply, self.calls = reply, 0

    def complete(self, system, user):
        self.calls += 1
        return self.reply


@pytest.mark.parametrize("text,action", [
    ("next", "next"), ("Next step", "next"), ("okay next", "next"), ("I'm ready", "next"),
    ("continue", "next"), ("What's next?", "next"), ("go back", "previous"), ("previous step", "previous"),
    ("repeat that", "repeat"), ("say that again", "repeat"), ("Pardon?", "repeat"),
    ("step 3", "goto:3"), ("go to step 12", "goto:12"),
])
def test_classify_navigation_phrases_without_calling_llm(text, action):
    llm = FakeLLM()
    intent = classify(text, Session(), llm)
    assert (intent.kind, intent.action) == ("navigate", action)
    assert llm.calls == 0


def test_classify_falls_back_to_llm_for_other_text():
    assert classify("how do I make dal tadka", Session(), FakeLLM("FIND")).kind == "find_recipe"
    assert classify("how much salt should I add", Session(), FakeLLM("QUESTION")).kind == "question"
    assert classify("what is a pinch", Session(), FakeLLM("something odd")).kind == "question"


def test_a_question_mentioning_a_step_is_not_navigation():
    llm = FakeLLM("QUESTION")
    assert classify("how much salt in step 3", Session(), llm).kind == "question"
    assert llm.calls == 1


def test_naming_a_dish_we_have_means_find_without_asking_the_model():
    llm = FakeLLM("QUESTION")
    assert classify("how do I make dal tadka", Session(), llm, None, ["dal-tadka"]).kind == "find_recipe"
    assert llm.calls == 0


def test_naming_another_dish_while_cooking_switches_only_when_asking_to_make_it():
    cooking = Session(recipe_id="dal-tadka")
    assert classify("how do I cook jeera rice", cooking, FakeLLM("QUESTION"), "Dal Tadka", ["jeera-rice"]).kind == "find_recipe"
    assert classify("is jeera rice spicy", cooking, FakeLLM("QUESTION"), "Dal Tadka", ["jeera-rice"]).kind == "question"


def test_question_about_the_dish_being_cooked_stays_a_question():
    cooking = Session(recipe_id="dal-tadka")
    assert classify("can I use ghee in dal tadka", cooking, FakeLLM("QUESTION"), "Dal Tadka", ["dal-tadka"]).kind == "question"


@pytest.mark.parametrize("text", [
    "How much sugar goes into gajar halwa?", "Can I use brown rice for basmati rice?",
    "Can I make dal tadka in an air fryer?", "I am cooking dal tadka for 8 people. How much toor dal?",
    "How many calories are in gajar halwa?",
])
def test_a_question_about_a_named_dish_is_a_question_when_nothing_is_being_cooked(text):
    from tests.conftest import ScriptedLLM
    assert classify(text, Session(), ScriptedLLM(classify="FIND"), None, ["some-dish"]).kind == "question"


@pytest.mark.parametrize("text", [
    "Jeera rice", "I want dal tadka", "How do I make jeera rice?", "What is the recipe for gajar halwa?", "Let's cook aloo paratha",
])
def test_asking_to_cook_a_named_dish_finds_the_recipe(text):
    from tests.conftest import ScriptedLLM
    assert classify(text, Session(), ScriptedLLM(classify="QUESTION"), None, ["some-dish"]).kind == "find_recipe"


def test_need_inside_a_question_does_not_start_the_recipe():
    from tests.conftest import ScriptedLLM
    for text in ["How much water do I need for basmati rice?", "What do I need to fry shankarpali?"]:
        assert classify(text, Session(), ScriptedLLM(classify="FIND"), None, ["some-dish"]).kind == "question"


@pytest.mark.parametrize("said", [
    "Next please.", "Next, please.", "Next step please", "The next step.", "Go to the next step",
    "Okay, what's the next step?", "Move to the next one", "Now next", "Next next", "Next one please",
    "Next recipe step", "Please go to the next step now", "And then?",
])
def test_natural_ways_of_saying_next_move_to_the_next_step_without_asking_the_model(said):
    llm = FakeLLM("FIND")
    intent = classify(said, Session(recipe_id="dal"), llm, "Dal Tadka")
    assert (intent.kind, intent.action) == ("navigate", "next") and llm.calls == 0


@pytest.mark.parametrize("said,action", [("Repeat please.", "repeat"), ("Go back, please", "previous"),
                                         ("Okay, previous step please", "previous")])
def test_polite_repeat_and_back_are_understood(said, action):
    intent = classify(said, Session(recipe_id="dal"), FakeLLM(), "Dal Tadka")
    assert (intent.kind, intent.action) == ("navigate", action)


@pytest.mark.parametrize("said", ["What do I add next?", "Next time can I use butter?", "How long until the next step?"])
def test_questions_that_merely_mention_next_are_not_navigation(said):
    assert classify(said, Session(recipe_id="dal"), FakeLLM(), "Dal Tadka").kind == "question"


def test_very_long_text_is_not_checked_as_a_command():
    said = "next" + " now" * 30000 + " x"
    started = time.perf_counter()
    intent = classify(said, Session(recipe_id="dal"), FakeLLM(), "Dal Tadka")
    assert intent.kind == "question" and time.perf_counter() - started < 1
