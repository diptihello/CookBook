from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import chromadb

from cookbook.models import Chunk, Recipe


class RecipeStore:
    """Chroma vector index of recipe chunks plus the full recipes saved as JSON."""

    def __init__(self, path: str, embedding_function=None) -> None:
        self._dir = Path(path)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._recipes_file = self._dir / "recipes.json"
        client = chromadb.PersistentClient(path=str(self._dir / "chroma"))
        kwargs = {"embedding_function": embedding_function} if embedding_function is not None else {}
        self._collection = client.get_or_create_collection(
            "chunks", metadata={"hnsw:space": "cosine"}, **kwargs
        )

    def add(self, recipe: Recipe, chunks: list[Chunk]) -> None:
        # Index first, save the recipe JSON last, so a failure never leaves a recipe
        # that looks stored but has no searchable chunks.
        # Replace any older chunks of this recipe so re-ingesting never duplicates.
        self._collection.delete(where={"recipe_id": recipe.id})
        if chunks:
            self._collection.add(
                ids=[c.id for c in chunks],
                documents=[c.text for c in chunks],
                metadatas=[{"recipe_id": c.recipe_id, "kind": c.kind, "order": c.order} for c in chunks],
            )
        recipes = self._load()
        recipes[recipe.id] = asdict(recipe)
        self._recipes_file.write_text(json.dumps(recipes, indent=2, ensure_ascii=False), encoding="utf-8")

    def get_recipe(self, recipe_id: str) -> Recipe | None:
        data = self._load().get(recipe_id)
        return Recipe(**data) if data else None

    def list_titles(self) -> list[tuple[str, str]]:
        return [(rid, data["title"]) for rid, data in self._load().items()]

    def search(self, query: str, k: int = 5, recipe_id: str | None = None) -> list[tuple[Chunk, float]]:
        where = {"recipe_id": recipe_id} if recipe_id else None
        count = len(self._collection.get(where=where, include=[])["ids"]) if where else self._collection.count()
        if count == 0:
            return []
        result = self._collection.query(query_texts=[query], n_results=min(k, count), where=where)
        hits = []
        for cid, doc, meta, dist in zip(
            result["ids"][0], result["documents"][0], result["metadatas"][0], result["distances"][0]
        ):
            chunk = Chunk(id=cid, recipe_id=meta["recipe_id"], kind=meta["kind"], order=meta["order"], text=doc)
            hits.append((chunk, 1.0 - float(dist)))
        return hits

    def _load(self) -> dict:
        if not self._recipes_file.exists():
            return {}
        return json.loads(self._recipes_file.read_text(encoding="utf-8"))
