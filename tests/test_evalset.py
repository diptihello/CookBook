import os

import pytest

from cookbook import evaluate
from cookbook.evalset import ANSWERABLE, OUT_OF_LIBRARY, SCALING


def test_the_question_sets_meet_the_phase_6_sizes():
    assert len(OUT_OF_LIBRARY) >= 30 and len(set(OUT_OF_LIBRARY)) == len(OUT_OF_LIBRARY)
    assert len(ANSWERABLE) >= 15
    assert len(SCALING) >= 6


def test_every_expected_recipe_is_a_stored_recipe_id():
    import json
    from cookbook.config import DATA_DIR
    from pathlib import Path
    path = Path(DATA_DIR) / "recipes.json"
    if not path.exists():
        pytest.skip("recipes not ingested")
    data = json.loads(path.read_text(encoding="utf-8"))
    ids = {r["id"] for r in (data if isinstance(data, list) else data.values())}
    assert ({a.recipe_id for a in ANSWERABLE} | {s.recipe_id for s in SCALING}) <= ids


@pytest.mark.live
def test_the_quality_gate_passes_on_the_real_recipes():
    from cookbook.config import load_env
    load_env()
    if not os.environ.get("GROQ_API_KEY"):
        pytest.skip("no GROQ_API_KEY")
    from cookbook.config import DATA_DIR
    from cookbook.assistant import Assistant
    from cookbook.ingest.store import RecipeStore
    from cookbook.llm import LIGHT_GROQ_MODEL, GroqLLM
    report = evaluate.run(Assistant(RecipeStore(DATA_DIR), GroqLLM(), light_llm=GroqLLM(model=LIGHT_GROQ_MODEL)))
    assert report.passed(), evaluate.render(report)
