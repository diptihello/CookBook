from __future__ import annotations

import re
from dataclasses import dataclass, field

from cookbook.models import Recipe

INGREDIENTS_PER_PART = 4  # long ingredient lists are read a few at a time
NO_PREP_TEXT = "No special preparation needed."
NO_RECIPE_TEXT = "Tell me which recipe you want to cook first."


@dataclass
class Session:
    recipe_id: str | None = None
    stage: str = "preconditions"  # "preconditions" | "ingredients" | "steps"
    step: int = 0  # 1-based while stage == "steps"
    part: int = 0  # 0-based group of ingredients while stage == "ingredients"
    pending_candidates: list[tuple[str, str]] = field(default_factory=list)


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def get(self, session_id: str) -> Session:
        return self._sessions.setdefault(session_id, Session())

    def forget(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)


@dataclass
class NavResult:
    kind: str  # "preconditions" | "ingredients" | "step" | "end" | "no_recipe" | "out_of_range"
    text: str | None
    auto_next: bool = False  # the screen may move on by itself (never while cooking)


def _preconditions_text(recipe: Recipe) -> str:
    if not recipe.preconditions:
        return NO_PREP_TEXT
    return "Before you start. " + " ".join(p if p.endswith((".", "!", "?")) else p + "." for p in recipe.preconditions)


def _tidy(text: str) -> str:
    """Pages often have doubled brackets like '((optional))'. Say them once."""
    text = re.sub(r"\(\(+", "(", text)
    return re.sub(r"\)\)+", ")", text)


def _ingredient_parts(recipe: Recipe) -> list[list[str]]:
    items = [_tidy(i) for i in recipe.ingredients]
    return [items[i:i + INGREDIENTS_PER_PART] for i in range(0, len(items), INGREDIENTS_PER_PART)] or [[]]


def _ingredients_text(recipe: Recipe, part: int = 0) -> str:
    parts = _ingredient_parts(recipe)
    part = min(max(part, 0), len(parts) - 1)
    body = "; ".join(parts[part]) + "."
    if len(parts) == 1:
        text = "You will need: " + body
    elif part == 0:
        text = f"You will need, part 1 of {len(parts)}: {body}"
    else:
        text = f"Ingredients, part {part + 1} of {len(parts)}: {body}"
    if part < len(parts) - 1:
        return text
    if len(parts) > 1:
        text += " That is everything you need."
    return text + " Say next when you are ready to cook."


def _step_text(recipe: Recipe, number: int) -> str:
    return f"Step {number}: {recipe.steps[number - 1]}"


def _render(session: Session, recipe: Recipe) -> NavResult:
    if session.stage == "preconditions":
        return NavResult("preconditions", _preconditions_text(recipe), auto_next=True)
    if session.stage == "ingredients":
        more = session.part + 1 < len(_ingredient_parts(recipe))
        return NavResult("ingredients", _ingredients_text(recipe, session.part), auto_next=more)
    return NavResult("step", _step_text(recipe, session.step))


def navigate(session: Session, recipe: Recipe | None, action: str) -> NavResult:
    """Move through a recipe: pre-conditions, then ingredients, then steps."""
    if action == "start":
        if recipe is None:
            return NavResult("no_recipe", NO_RECIPE_TEXT)
        session.recipe_id, session.stage, session.step, session.part = recipe.id, "preconditions", 0, 0
        session.pending_candidates = []
        return _render(session, recipe)

    if recipe is None or session.recipe_id is None:
        return NavResult("no_recipe", NO_RECIPE_TEXT)

    total = len(recipe.steps)
    if action == "repeat":
        return _render(session, recipe)

    if action == "next":
        if session.stage == "preconditions":
            session.stage, session.part = "ingredients", 0
        elif session.stage == "ingredients":
            if session.part + 1 < len(_ingredient_parts(recipe)):
                session.part += 1
            else:
                session.stage, session.step = "steps", 1
        elif session.step >= total:
            return NavResult("end", "That was the last step. Your dish is ready. Enjoy!")
        else:
            session.step += 1
        return _render(session, recipe)

    if action == "previous":
        if session.stage == "steps":
            if session.step > 1:
                session.step -= 1
            else:
                session.stage, session.step = "ingredients", 0
                session.part = len(_ingredient_parts(recipe)) - 1
        elif session.stage == "ingredients":
            if session.part > 0:
                session.part -= 1
            else:
                session.stage = "preconditions"
        return _render(session, recipe)

    if action.startswith("goto:"):
        try:
            number = int(action.split(":", 1)[1])
        except ValueError:
            return NavResult("out_of_range", f"There are only {total} steps.")
        if not 1 <= number <= total:
            return NavResult("out_of_range", f"There are only {total} steps.")
        session.stage, session.step = "steps", number
        return _render(session, recipe)

    raise ValueError(f"unknown navigation action: {action}")
