from cookbook.ingest.chunk import chunk_recipe
from cookbook.models import Recipe


def _recipe(**kw):
    base = dict(id="dal", title="Dal Tadka", source_url="https://x/dal",
                ingredients=["1 cup dal", "salt"], steps=["Wash dal.", "Cook dal.", "Add tadka."])
    base.update(kw)
    return Recipe(**base)


def test_chunk_recipe_creates_ordered_step_chunks():
    chunks = chunk_recipe(_recipe())
    steps = [c for c in chunks if c.kind == "step"]
    assert [c.order for c in steps] == [1, 2, 3]
    assert all("Dal Tadka" in c.text for c in chunks)
    assert all(c.recipe_id == "dal" for c in chunks)
    assert len({c.id for c in chunks}) == len(chunks)


def test_preconditions_chunk_only_when_present():
    kinds = lambda r: [c.kind for c in chunk_recipe(r)]
    assert "preconditions" not in kinds(_recipe())
    assert "preconditions" in kinds(_recipe(preconditions=["Prep time: 10 minutes"]))


def test_tips_chunk_only_when_present():
    assert "tips" not in [c.kind for c in chunk_recipe(_recipe())]
    assert "tips" in [c.kind for c in chunk_recipe(_recipe(tips=["Use ghee."]))]


def test_ingredients_chunk_lists_all_ingredients():
    ing = next(c for c in chunk_recipe(_recipe()) if c.kind == "ingredients")
    assert "1 cup dal" in ing.text and "salt" in ing.text
