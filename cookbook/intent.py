from __future__ import annotations

import re
from dataclasses import dataclass

from cookbook.llm import LLMClient
from cookbook.session import Session

_NEXT = re.compile(r"^(?:ok(?:ay)?[, ]*)?(?:next(?: step| one)?|continue|go on|go ahead|ready|i(?:'m| am) ready|done|what(?:'s| is) next|and then|then what|proceed)[.!? ]*$", re.I)
_PREVIOUS = re.compile(r"^(?:go back|back|previous(?: step)?|last step|the step before|go to the previous(?: step)?)[.!? ]*$", re.I)
_REPEAT = re.compile(r"^(?:repeat(?: that| it| the step)?|say (?:that|it) again|again|once more|pardon|what(?: did you say)?|come again)[.!? ]*$", re.I)
_MAKE = re.compile(r"\b(make|makes|cook|cooking|prepare|recipe|teach|show me|want|let'?s|start)\b", re.I)
_GOTO = re.compile(r"^(?:go to |jump to |show |take me to |read )?step (?:number )?(\d+)[.!? ]*$", re.I)

CLASSIFY_SYSTEM = (
    "Decide what a home cook wants. Reply with exactly one word: "
    "FIND if she is asking for or naming a dish or recipe to cook, including a dish different "
    "from the one she is already cooking, "
    "otherwise QUESTION (a question about cooking, an ingredient or a quantity)."
)


@dataclass
class Intent:
    kind: str  # "find_recipe" | "navigate" | "question"
    action: str | None = None


def classify(text_en: str, session: Session, llm: LLMClient, current_dish: str | None = None,
             named_recipe_ids: list[str] | None = None) -> Intent:
    text = text_en.strip()
    if _NEXT.match(text):
        return Intent("navigate", "next")
    if _PREVIOUS.match(text):
        return Intent("navigate", "previous")
    if _REPEAT.match(text):
        return Intent("navigate", "repeat")
    goto = _GOTO.match(text)
    if goto:
        return Intent("navigate", f"goto:{int(goto.group(1))}")
    # She named a dish we have. Do not leave that to a small model.
    named = named_recipe_ids or []
    if named and (session.recipe_id is None or (session.recipe_id not in named and _MAKE.search(text))):
        return Intent("find_recipe")
    hint = f"(She is currently cooking: {current_dish}.)\n" if current_dish else ""
    reply = llm.complete(CLASSIFY_SYSTEM, hint + text).strip().upper()
    return Intent("find_recipe") if reply.startswith("FIND") else Intent("question")
