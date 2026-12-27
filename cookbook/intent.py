from __future__ import annotations

import re
from dataclasses import dataclass

from cookbook.llm import LLMClient
from cookbook.session import Session

_NEXT = re.compile(
    r"^(?:(?:next )*next(?: (?:step|one|part|recipe step))?|the next (?:step|one|part)"
    r"|(?:go|move)(?: on)? to (?:the )?next(?: (?:step|one|part))?|what(?:'s| is) (?:the )?next(?: step)?"
    r"|continue|go on|go ahead|ready|i(?:'m| am) ready|done|and then|then what|proceed)$", re.I)
_PREVIOUS = re.compile(r"^(?:go back|back|previous(?: step)?|last step|the step before|go to the previous(?: step)?)$", re.I)
_REPEAT = re.compile(r"^(?:repeat(?: that| it| the step)?|say (?:that|it) again|again|once more|pardon|what(?: did you say)?|come again)$", re.I)
_ANOTHER = re.compile(
    r"^(?:(?:search|show(?: me)?|find|try|choose|pick)(?: for)? )?(?:an?other|a different|a new|some other|any other|other) (?:recipe|dish)$", re.I)
_CLOSE = re.compile(
    r"^(?:(?:i (?:want|would like) to |i'd like to )?(?:close|stop|exit|quit)(?: (?:the )?app)?|stop cooking|good ?bye|bye(?: bye)?)$", re.I)
_WAIT = re.compile(r"^(?:wait|hold on|pause)(?: (?:a )?(?:minute|moment|second|bit))?$", re.I)
_MAKE = re.compile(r"\b(make|makes|cook|cooking|prepare|recipe|teach|show me|want|let'?s|start)\b", re.I)
_START = re.compile(
    r"\b(?:recipe|teach me|show me|let'?s|how (?:do|can|would|should) (?:i|you|we) (?:make|cook|prepare)|how to (?:make|cook|prepare)"
    r"|(?:want|wanna|like|need|going) to (?:make|cook|prepare))", re.I)
_QUESTION = re.compile(r"^(?:how|what|which|can|could|does|do|is|are|should|why|when|where|will|would)\b", re.I)
_GOTO = re.compile(r"^(?:go to |jump to |show |take me to |read )?step (?:number )?(\d+)[.!? ]*$", re.I)

_POLITE_START = re.compile(r"^(?:(?:ok|okay|alright|all right|yes|so|now|and|please) )+", re.I)
_POLITE_END = re.compile(r"(?: (?:please|now))+$", re.I)


MAX_COMMAND_CHARS = 100  # no command is longer; also keeps the patterns quick on huge input


def _command(pattern: re.Pattern, text: str) -> bool:
    """Is the whole utterance this command? Punctuation and words like "please" do not matter."""
    if len(text) > MAX_COMMAND_CHARS:
        return False
    words = " ".join(re.sub(r"[.,!?]", " ", text).split())
    return bool(pattern.match(words) or pattern.match(_POLITE_END.sub("", _POLITE_START.sub("", words))))


def leaving(text: str) -> str | None:
    """Does she want to leave this recipe? "another" (pick a new one), "close" (finish), "wait" (stop for now) or None."""
    if _command(_ANOTHER, text):
        return "another"
    if _command(_CLOSE, text):
        return "close"
    if _command(_WAIT, text):
        return "wait"
    return None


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


def _wants_recipe(text: str) -> bool:
    """She named a dish and nothing is being cooked: is she asking to cook it, or asking about it?
    "How much sugar for gajar halwa?" is a question; "I want gajar halwa" or just "gajar halwa" is a request."""
    if _START.search(text):
        return True
    return not (_QUESTION.match(text) or text.endswith("?"))


def classify(text_en: str, session: Session, llm: LLMClient, current_dish: str | None = None,
             named_recipe_ids: list[str] | None = None) -> Intent:
    text = text_en.strip()
    if _command(_NEXT, text):
        return Intent("navigate", "next")
    if _command(_PREVIOUS, text):
        return Intent("navigate", "previous")
    if _command(_REPEAT, text):
        return Intent("navigate", "repeat")
    goto = _GOTO.match(text)
    if goto:
        return Intent("navigate", f"goto:{int(goto.group(1))}")
    # She named a dish we have. Do not leave that to a small model.
    named = named_recipe_ids or []
    if named and session.recipe_id is None:
        return Intent("find_recipe" if _wants_recipe(text) else "question")
    if named and session.recipe_id is not None and session.recipe_id not in named and _MAKE.search(text):
        return Intent("find_recipe")
    hint = f"(She is currently cooking: {current_dish}.)\n" if current_dish else ""
    reply = llm.complete(CLASSIFY_SYSTEM, hint + text).strip().upper()
    return Intent("find_recipe") if reply.startswith("FIND") else Intent("question")
