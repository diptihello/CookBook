from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Recipe:
    id: str
    title: str
    source_url: str
    servings: str | None = None
    preconditions: list[str] = field(default_factory=list)
    ingredients: list[str] = field(default_factory=list)
    steps: list[str] = field(default_factory=list)
    tips: list[str] = field(default_factory=list)


@dataclass
class Chunk:
    id: str
    recipe_id: str
    kind: str  # "overview" | "preconditions" | "ingredients" | "step" | "tips"
    order: int
    text: str
