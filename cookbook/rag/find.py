from __future__ import annotations

import re

from cookbook import config
from cookbook.ingest.parse import recipe_id_for_url
from cookbook.ingest.targets import TARGET_RECIPES, TargetRecipe
from cookbook.llm import LLMClient

_ORDINALS = {
    # Bare "one"/"two" are left out on purpose: "the second one" contains "one".
    0: ("first", "1st", "1"),
    1: ("second", "2nd", "2"),
    2: ("third", "3rd", "3"),
}


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def display_names(targets: list[TargetRecipe] = TARGET_RECIPES) -> dict[str, str]:
    """recipe_id -> the friendly dish name (for example 'Dal Tadka')."""
    return {recipe_id_for_url(t.url): t.name for t in targets}


def names_in_text(text: str, targets: list[TargetRecipe] = TARGET_RECIPES) -> list[str]:
    """Recipe ids whose name or alias appears as whole words in the text.
    A match inside a longer match (rice inside jeera rice) is dropped."""
    padded = f" {_norm(text)} "
    spans: list[tuple[int, int, str]] = []
    for target in targets:
        for phrase in [target.name, *target.aliases]:
            needle = f" {_norm(phrase)} "
            start = padded.find(needle)
            if start >= 0:
                spans.append((start, start + len(needle), recipe_id_for_url(target.url)))
    kept = []
    for span in spans:
        inside_longer = any(
            other is not span and other[0] <= span[0] and span[1] <= other[1]
            and (other[1] - other[0]) > (span[1] - span[0])
            for other in spans
        )
        if not inside_longer:
            kept.append(span)
    ids: list[str] = []
    for _, _, recipe_id in sorted(kept):
        if recipe_id not in ids:
            ids.append(recipe_id)
    return ids


VERIFY_SYSTEM = (
    "A cook asked for something. These are the only dishes we have, numbered. Reply with the numbers of "
    "the dishes she is actually asking to cook, separated by commas. Reply NONE if she is asking for a "
    "different dish that is not in the list, or for something that is not a dish on the list."
)


def _verified(candidates: list[tuple[str, str]], query_en: str, llm: LLMClient) -> list[tuple[str, str]]:
    """Similar-sounding is not enough (palak paneer is not paneer paratha): let a model confirm."""
    menu = "\n".join(f"{i + 1}. {name}" for i, (_, name) in enumerate(candidates))
    reply = llm.complete(VERIFY_SYSTEM, f"{menu}\n\nShe asked: {query_en}").strip().upper()
    if reply.startswith("NONE"):
        return []
    picked = {int(n) for n in re.findall(r"\d+", reply) if 1 <= int(n) <= len(candidates)}
    return [c for i, c in enumerate(candidates, start=1) if i in picked]


def find_recipe_candidates(store, query_en: str, targets: list[TargetRecipe] = TARGET_RECIPES,
                           verifier: LLMClient | None = None) -> list[tuple[str, str]]:
    """Which stored recipes might the cook mean? Returns up to 3 (recipe_id, dish name).

    Named dishes and aliases win. Otherwise the best semantic matches are offered, together
    when they are about equally good. An empty list means we do not have that dish.
    """
    names = display_names(targets)
    stored = {rid for rid, _ in store.list_titles()}

    named = [rid for rid in names_in_text(query_en, targets) if rid in stored]
    if named:
        found = [(rid, names.get(rid, rid)) for rid in named[:3]]
        # "fried rice" contains "rice": let a model confirm that she means exactly these dishes.
        return _verified(found, query_en, verifier) if verifier is not None else found

    best: dict[str, float] = {}
    for chunk, score in store.search(query_en, k=12):
        best[chunk.recipe_id] = max(best.get(chunk.recipe_id, 0.0), score)
    ranked = sorted(best.items(), key=lambda item: item[1], reverse=True)
    if not ranked or ranked[0][1] < config.FIND_MIN_SCORE:
        return []
    top = ranked[0][1]
    close = [(rid, sc) for rid, sc in ranked if sc >= config.FIND_MIN_SCORE and top - sc <= config.FIND_CLOSE_DELTA]
    titles = dict(store.list_titles())
    found = [(rid, names.get(rid, titles.get(rid, rid))) for rid, _ in close[:3]]
    return _verified(found, query_en, verifier) if verifier is not None else found


CHOOSE_SYSTEM = (
    "A cook was asked which of these dishes she means. Reply with only the number of the one "
    "she chose, or NONE if her reply does not choose one."
)


def choose_recipe(candidates: list[tuple[str, str]], reply_text: str, llm: LLMClient,
                  targets: list[TargetRecipe] = TARGET_RECIPES) -> str | None:
    """Map her answer ('the second one', 'dal tadka') to one of the candidates."""
    words = _norm(reply_text).split()
    for index, (recipe_id, _) in enumerate(candidates):
        if index in _ORDINALS and any(w in words for w in _ORDINALS[index]):
            # Only trust an ordinal when no other candidate's number or ordinal appears too.
            others = [w for i, ws in _ORDINALS.items() if i != index and i < len(candidates) for w in ws]
            if not any(w in words for w in others):
                return recipe_id
    allowed = {rid for rid, _ in candidates}
    named = [rid for rid in names_in_text(reply_text, targets) if rid in allowed]
    if len(named) == 1:
        return named[0]
    menu = "\n".join(f"{i + 1}. {name}" for i, (_, name) in enumerate(candidates))
    answer = llm.complete(CHOOSE_SYSTEM, f"{menu}\n\nHer reply: {reply_text}").strip()
    match = re.match(r"\d+", answer)
    if match and 1 <= int(match.group()) <= len(candidates):
        return candidates[int(match.group()) - 1][0]
    return None
