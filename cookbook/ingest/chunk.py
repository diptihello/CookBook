from __future__ import annotations

from cookbook.models import Chunk, Recipe


def chunk_recipe(recipe: Recipe) -> list[Chunk]:
    """Split a recipe into searchable chunks. Every chunk's text starts with the recipe title."""
    title = recipe.title
    chunks = [
        Chunk(f"{recipe.id}:overview", recipe.id, "overview", 0,
              f"{title}. Recipe from {recipe.source_url}"),
    ]
    if recipe.preconditions:
        chunks.append(Chunk(
            f"{recipe.id}:preconditions", recipe.id, "preconditions", 0,
            f"{title} - before you start: " + "; ".join(recipe.preconditions)))
    chunks.append(Chunk(
        f"{recipe.id}:ingredients", recipe.id, "ingredients", 0,
        f"{title} - ingredients: " + "; ".join(recipe.ingredients)))
    for number, step in enumerate(recipe.steps, start=1):
        chunks.append(Chunk(
            f"{recipe.id}:step:{number}", recipe.id, "step", number,
            f"{title} - step {number}: {step}"))
    if recipe.tips:
        chunks.append(Chunk(
            f"{recipe.id}:tips", recipe.id, "tips", 0,
            f"{title} - tips: " + " ".join(recipe.tips)))
    return chunks
