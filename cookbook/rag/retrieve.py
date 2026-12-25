from __future__ import annotations

from cookbook import config
from cookbook.ingest.store import RecipeStore
from cookbook.models import Chunk


def retrieve(store: RecipeStore, query_en: str, k: int = 5,
             recipe_id: str | None = None) -> list[tuple[Chunk, float]]:
    """Top-k chunks for the query, dropping anything below MIN_SCORE."""
    hits = store.search(query_en, k=k, recipe_id=recipe_id)
    return [(chunk, score) for chunk, score in hits if score >= config.MIN_SCORE]
