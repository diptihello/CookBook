from __future__ import annotations

from cookbook import config
from cookbook.ingest.chunk import chunk_recipe
from cookbook.ingest.store import RecipeStore
from cookbook.models import Chunk

# Always shown with a matched recipe, so quantities and servings can be scaled in proportion.
_ALWAYS_WITH_RECIPE = ("ingredients", "preconditions")


def retrieve(store: RecipeStore, query_en: str, k: int = 5,
             recipe_id: str | None = None) -> list[tuple[Chunk, float]]:
    """Top-k chunks for the query, dropping anything below MIN_SCORE.

    For every recipe that matched, its ingredients and pre-conditions (servings) chunks are
    added too, so questions about quantities can be answered or scaled from the recipe.
    """
    hits = [(c, s) for c, s in store.search(query_en, k=k, recipe_id=recipe_id) if s >= config.MIN_SCORE]
    seen = {c.id for c, _ in hits}
    best: dict[str, float] = {}
    for chunk, score in hits:
        best[chunk.recipe_id] = max(best.get(chunk.recipe_id, 0.0), score)
    for rid, score in best.items():
        recipe = store.get_recipe(rid)
        if recipe is None:
            continue
        for extra in chunk_recipe(recipe):
            if extra.kind in _ALWAYS_WITH_RECIPE and extra.id not in seen:
                hits.append((extra, score))
                seen.add(extra.id)
    return hits
