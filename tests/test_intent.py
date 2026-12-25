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
