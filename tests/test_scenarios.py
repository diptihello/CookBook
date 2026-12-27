"""Edge cases as conversations. To add one, add it to scenarios.json."""
import pytest

from tests import scenarios


@pytest.mark.parametrize("scenario", scenarios.load(), ids=lambda s: s["name"])
def test_scenario(scenario, store):
    assert scenarios.run(scenario, store) == []


def test_a_wrong_expectation_is_reported(store):
    problems = scenarios.run({"name": "x", "turns": [{"say": "next", "kind": "answer", "contains": "zebra"}]}, store)
    assert len(problems) == 2 and "turn 1" in problems[0]


@pytest.mark.parametrize("turn", [{"say": "next", "knwon": True}, {"say": "next", "model": {"clasify": "FIND"}}])
def test_a_typo_in_a_scenario_is_an_error_not_a_silent_pass(turn, store):
    with pytest.raises(ValueError):
        scenarios.run({"name": "x", "turns": [turn]}, store)
