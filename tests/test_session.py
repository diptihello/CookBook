from cookbook.models import Recipe
from cookbook.session import NO_PREP_TEXT, Session, SessionStore, navigate


def _recipe(pre=("Prep time: 10 minutes",), steps=("Wash dal.", "Cook dal.", "Add tadka.")):
    return Recipe(id="dal", title="Dal", source_url="u", preconditions=list(pre),
                  ingredients=["1 cup dal", "salt"], steps=list(steps))


def _started(recipe=None):
    recipe = recipe or _recipe()
    s = Session()
    navigate(s, recipe, "start")
    return s, recipe


def test_start_returns_preconditions_first():
    s = Session()
    r = navigate(s, _recipe(), "start")
    assert r.kind == "preconditions" and "Prep time: 10 minutes" in r.text
    assert s.recipe_id == "dal" and s.stage == "preconditions"


def test_start_with_no_preconditions_says_no_special_preparation():
    r = navigate(Session(), _recipe(pre=()), "start")
    assert r.kind == "preconditions" and r.text == NO_PREP_TEXT


def test_next_goes_preconditions_then_ingredients_then_step_1():
    s, rec = _started()
    r1 = navigate(s, rec, "next")
    assert r1.kind == "ingredients" and "1 cup dal" in r1.text and "salt" in r1.text
    r2 = navigate(s, rec, "next")
    assert r2.kind == "step" and r2.text == "Step 1: Wash dal." and s.step == 1
    assert navigate(s, rec, "next").text == "Step 2: Cook dal."


def test_next_after_last_step_returns_end_and_step_unchanged():
    s, rec = _started()
    s.stage, s.step = "steps", 3
    r = navigate(s, rec, "next")
    assert r.kind == "end" and s.step == 3 and s.stage == "steps"


def test_previous_from_step_1_returns_ingredients_and_from_ingredients_returns_preconditions():
    s, rec = _started()
    s.stage, s.step = "steps", 1
    assert navigate(s, rec, "previous").kind == "ingredients"
    assert navigate(s, rec, "previous").kind == "preconditions"
    assert navigate(s, rec, "previous").kind == "preconditions"  # stays at the start


def test_previous_within_steps_goes_back_one():
    s, rec = _started()
    s.stage, s.step = "steps", 3
    assert navigate(s, rec, "previous").text == "Step 2: Cook dal."


def test_repeat_returns_same_part():
    s, rec = _started()
    navigate(s, rec, "next")
    navigate(s, rec, "next")
    assert navigate(s, rec, "repeat").text == "Step 1: Wash dal."
    assert navigate(s, rec, "repeat").text == "Step 1: Wash dal."


def test_navigate_without_recipe_returns_no_recipe():
    for action in ("next", "previous", "repeat", "goto:2", "start"):
        assert navigate(Session(), None, action).kind == "no_recipe"


def test_goto_step_n_jumps_into_steps_stage():
    s, rec = _started()
    r = navigate(s, rec, "goto:3")
    assert r.kind == "step" and r.text == "Step 3: Add tadka." and s.stage == "steps"


def test_goto_out_of_range():
    s, rec = _started()
    for action in ("goto:0", "goto:4", "goto:abc"):
        assert navigate(s, rec, action).kind == "out_of_range"


def test_start_clears_pending_candidates_and_session_store_is_per_id():
    store = SessionStore()
    a = store.get("a")
    a.pending_candidates = [("x", "X")]
    navigate(a, _recipe(), "start")
    assert a.pending_candidates == []
    assert store.get("a") is a and store.get("b") is not a


def test_ingredients_are_spoken_without_doubled_brackets():
    rec = _recipe()
    rec.ingredients = ["1 cup dal ((split pigeon peas))", "salt (to taste)"]
    s = Session()
    navigate(s, rec, "start")
    text = navigate(s, rec, "next").text
    assert "((" not in text and "))" not in text and "1 cup dal (split pigeon peas)" in text
