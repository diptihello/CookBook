from __future__ import annotations

import re
from dataclasses import dataclass, field

from cookbook.models import Recipe

NO_PREP_TEXT = "No special preparation needed."
NO_RECIPE_TEXT = "Tell me which recipe you want to cook first."


@dataclass
class Session:
    recipe_id: str | None = None
    stage: str = "preconditions"  # "preconditions" | "ingredients" | "steps"
    step: int = 0  # 1-based while stage == "steps"
    pending_candidates: list[tuple[str, str]] = field(default_factory=list)


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def get(self, session_id: str) -> Session:
        return self._sessions.setdefault(session_id, Session())


@dataclass
class NavResult:
    kind: str  # "preconditions" | "ingredients" | "step" | "end" | "no_recipe" | "out_of_range"
    text: str | None


def _preconditions_text(recipe: Recipe) -> str:
    if not recipe.preconditions:
        return NO_PREP_TEXT
    return "Before you start. " + " ".join(p if p.endswith((".", "!", "?")) else p + "." for p in recipe.preconditions)


def _tidy(text: str) -> str:
    """Pages often have doubled brackets like '((optional))'. Say them once."""
    text = re.sub(r"\(\(+", "(", text)
    return re.sub(r"\)\)+", ")", text)


def _ingredients_text(recipe: Recipe) -> str:
    return "You will need: " + "; ".join(_tidy(i) for i in recipe.ingredients) + "."


def _step_text(recipe: Recipe, number: int) -> str:
    return f"Step {number}: {recipe.steps[number - 1]}"


def _render(session: Session, recipe: Recipe) -> NavResult:
    if session.stage == "preconditions":
        return NavResult("preconditions", _preconditions_text(recipe))
    if session.stage == "ingredients":
        return NavResult("ingredients", _ingredients_text(recipe))
    return NavResult("step", _step_text(recipe, session.step))


def navigate(session: Session, recipe: Recipe | None, action: str) -> NavResult:
    """Move through a recipe: pre-conditions, then ingredients, then steps."""
    if action == "start":
        if recipe is None:
            return NavResult("no_recipe", NO_RECIPE_TEXT)
        session.recipe_id, session.stage, session.step = recipe.id, "preconditions", 0
        session.pending_candidates = []
        return _render(session, recipe)

    if recipe is None or session.recipe_id is None:
        return NavResult("no_recipe", NO_RECIPE_TEXT)

    total = len(recipe.steps)
    if action == "repeat":
        return _render(session, recipe)

    if action == "next":
        if session.stage == "preconditions":
            session.stage = "ingredients"
        elif session.stage == "ingredients":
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
        elif session.stage == "ingredients":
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
