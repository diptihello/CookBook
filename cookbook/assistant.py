from __future__ import annotations

import re
from dataclasses import dataclass

from cookbook.config import EXHAUSTED_MESSAGE, UNKNOWN_MESSAGES
from cookbook.ingest.chunk import chunk_recipe
from cookbook.intent import classify, leaving
from cookbook.llm import LLMClient, LLMError, LLMRateLimited
from cookbook.rag.answer import answer, general_answer
from cookbook.rag.find import choose_recipe, display_names, find_recipe_candidates, names_in_text
from cookbook.rag.retrieve import retrieve
from cookbook.session import SessionStore, navigate

DIDNT_CATCH = "Sorry, I didn't catch that. Please say it again."
TROUBLE = "Sorry, I'm having trouble right now. Please try again in a moment."
GOODBYE = "Goodbye. Tap a dish when you want to cook again."
WAITING = "Okay, I'll wait. Say next or repeat when you are ready."
# What speech-to-text has written when she said just "rice".
MISHEARD_RICE = {"raiz", "rise", "3"}

# Ways speech-to-text writes "aloo sabji". Kept out of the dish aliases, which are sent to the
# recogniser as spelling hints and would teach it these spellings.
_MISHEARD_ALOO_SABJI = re.compile(
    r"\b(?:a lusabji|lusabji|(?:aaloo|aloo|alu|allu|a loo)[ ,]+(?:sabji|sabzi|subji|subzi|suopzi))\b", re.I)


@dataclass
class Reply:
    text: str
    known: bool = True
    kind: str = "answer"  # answer | general | new_search | closed | paused | navigate | ask_which | not_found | repeat_request
    recipe: str | None = None  # current dish title, for the screen
    stage: str | None = None
    step: int = 0
    auto_next: bool = False


class Assistant:
    """One turn of conversation: text in, text out. Voice and web pages sit around this."""

    def __init__(self, store, llm: LLMClient, sessions: SessionStore | None = None,
                 light_llm: LLMClient | None = None) -> None:
        # light_llm handles the quick calls (what does she want? which dish?) so they
        # do not use up the main model's rate limit.
        self.store, self.llm = store, llm
        self.light_llm = light_llm or llm
        self.sessions = sessions or SessionStore()

    def handle(self, session_id: str, text: str, lang: str = "en") -> Reply:
        try:
            return self._handle(session_id, text, lang)
        except LLMRateLimited:
            return Reply(EXHAUSTED_MESSAGE, known=False, kind="error", **self._where(session_id))
        except LLMError:
            return Reply(TROUBLE, known=False, kind="error", **self._where(session_id))

    def _handle(self, session_id: str, text: str, lang: str) -> Reply:
        text = _MISHEARD_ALOO_SABJI.sub("aloo sabji", (text or "").strip())
        if not any(ch.isalnum() for ch in text):  # silence, or only punctuation
            return Reply(DIDNT_CATCH, kind="repeat_request", **self._where(session_id))

        wish = leaving(text)
        if wish == "wait":  # nothing moves on until she speaks again; her place is kept
            return Reply(WAITING, kind="paused", **self._where(session_id))
        if wish:
            self.sessions.forget(session_id)
            if wish == "close":
                return Reply(GOODBYE, kind="closed")
            return Reply("Which recipe would you like? I can help with: " + self._dishes() + ".", kind="new_search")

        session = self.sessions.get(session_id)

        if session.pending_candidates:
            chosen = choose_recipe(session.pending_candidates, text, self.light_llm)
            if chosen is None:
                return Reply(self._which(session.pending_candidates), kind="ask_which", **self._where(session_id))
            return self._start(session_id, chosen)

        # Only as the opening request: mid-recipe these words may mean something else.
        if session.recipe_id is None and text.strip(" .,!?").lower() in MISHEARD_RICE:
            text = "rice"

        current = self.store.get_recipe(session.recipe_id) if session.recipe_id else None
        stored = {rid for rid, _ in self.store.list_titles()}
        named = [rid for rid in names_in_text(text) if rid in stored]
        intent = classify(text, session, self.light_llm, self._name(current) if current else None, named)

        if intent.kind == "navigate":
            recipe = self.store.get_recipe(session.recipe_id) if session.recipe_id else None
            result = navigate(session, recipe, intent.action)
            known = result.kind != "no_recipe"
            return Reply(result.text, known=known, kind="navigate", auto_next=result.auto_next,
                         **self._where(session_id))

        if intent.kind == "find_recipe":
            candidates = find_recipe_candidates(self.store, text, verifier=self.light_llm)
            if not candidates:
                return Reply(self._not_found(), known=False, kind="not_found", **self._where(session_id))
            if len(candidates) > 1:
                session.pending_candidates = candidates
                return Reply(self._which(candidates), kind="ask_which", **self._where(session_id))
            return self._start(session_id, candidates[0][0])

        result = self._answer_question(text, session.recipe_id, lang)
        if not result.known:
            general = general_answer(text, self._recipe_text(session.recipe_id), lang, self.llm)
            if general.known:
                return Reply(general.text, kind="general", **self._where(session_id))
        if not result.known and session.recipe_id is None and not named:
            # Maybe she was asking for a dish loosely ("how do I make dal?"): offer matching recipes.
            # Not when she named a dish: then she asked about it, and "I don't know" is the honest reply.
            candidates = find_recipe_candidates(self.store, text, verifier=self.light_llm)
            if len(candidates) > 1:
                session.pending_candidates = candidates
                return Reply(self._which(candidates), kind="ask_which", **self._where(session_id))
            if candidates:
                return self._start(session_id, candidates[0][0])
        return Reply(result.text, known=result.known, kind="answer", **self._where(session_id))

    def _answer_question(self, text: str, recipe_id: str | None, lang: str):
        """While cooking, give the model the whole current recipe (short questions like
        "how many whistles?" match poorly in search). If it cannot answer, search every recipe."""
        recipe = self.store.get_recipe(recipe_id) if recipe_id else None
        if recipe is not None:
            hits = [(c, 1.0) for c in chunk_recipe(recipe) if c.kind != "overview"]
            result = answer(text, hits, lang, self.llm)
            if result.known:
                return result
        return answer(text, retrieve(self.store, text), lang, self.llm)

    def _recipe_text(self, recipe_id: str | None) -> str:
        recipe = self.store.get_recipe(recipe_id) if recipe_id else None
        return "\n".join(c.text for c in chunk_recipe(recipe) if c.kind != "overview") if recipe else ""

    def _start(self, session_id: str, recipe_id: str) -> Reply:
        session = self.sessions.get(session_id)
        recipe = self.store.get_recipe(recipe_id)
        result = navigate(session, recipe, "start")
        intro = f"Let's make {self._name(recipe)}. " if recipe else ""
        return Reply(intro + (result.text or ""), kind="navigate", auto_next=result.auto_next,
                     **self._where(session_id))

    def _where(self, session_id: str) -> dict:
        session = self.sessions.get(session_id)
        recipe = self.store.get_recipe(session.recipe_id) if session.recipe_id else None
        return {"recipe": self._name(recipe) if recipe else None,
                "stage": session.stage if recipe else None,
                "step": session.step if recipe else 0}

    @staticmethod
    def _name(recipe) -> str:
        return display_names().get(recipe.id, recipe.title)

    @staticmethod
    def _which(candidates: list[tuple[str, str]]) -> str:
        names = [name for _, name in candidates]
        return "Which one do you mean: " + ", ".join(names[:-1]) + (" or " if len(names) > 1 else "") + names[-1] + "?"

    def _not_found(self) -> str:
        return UNKNOWN_MESSAGES["en"] + " I can help with: " + self._dishes() + "."

    def _dishes(self) -> str:
        names = display_names()
        have = sorted({names[rid] for rid, _ in self.store.list_titles() if rid in names})
        return ", ".join(have or sorted(set(names.values())))
