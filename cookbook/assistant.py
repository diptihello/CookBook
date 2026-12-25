from __future__ import annotations

from dataclasses import dataclass

from cookbook.config import UNKNOWN_MESSAGES
from cookbook.intent import classify
from cookbook.llm import LLMClient
from cookbook.rag.answer import answer
from cookbook.rag.find import choose_recipe, display_names, find_recipe_candidates
from cookbook.rag.retrieve import retrieve
from cookbook.session import SessionStore, navigate

DIDNT_CATCH = "Sorry, I didn't catch that. Please say it again."


@dataclass
class Reply:
    text: str
    known: bool = True
    kind: str = "answer"  # answer | navigate | ask_which | not_found | repeat_request
    recipe: str | None = None  # current dish title, for the screen
    stage: str | None = None
    step: int = 0


class Assistant:
    """One turn of conversation: text in, text out. Voice and web pages sit around this."""

    def __init__(self, store, llm: LLMClient, sessions: SessionStore | None = None) -> None:
        self.store, self.llm = store, llm
        self.sessions = sessions or SessionStore()

    def handle(self, session_id: str, text: str, lang: str = "en") -> Reply:
        text = (text or "").strip()
        if not text:
            return Reply(DIDNT_CATCH, kind="repeat_request", **self._where(session_id))

        session = self.sessions.get(session_id)

        if session.pending_candidates:
            chosen = choose_recipe(session.pending_candidates, text, self.llm)
            if chosen is None:
                return Reply(self._which(session.pending_candidates), kind="ask_which", **self._where(session_id))
            return self._start(session_id, chosen)

        intent = classify(text, session, self.llm)

        if intent.kind == "navigate":
            recipe = self.store.get_recipe(session.recipe_id) if session.recipe_id else None
            result = navigate(session, recipe, intent.action)
            known = result.kind != "no_recipe"
            return Reply(result.text, known=known, kind="navigate", **self._where(session_id))

        if intent.kind == "find_recipe":
            candidates = find_recipe_candidates(self.store, text)
            if not candidates:
                return Reply(self._not_found(), known=False, kind="not_found", **self._where(session_id))
            if len(candidates) > 1:
                session.pending_candidates = candidates
                return Reply(self._which(candidates), kind="ask_which", **self._where(session_id))
            return self._start(session_id, candidates[0][0])

        hits = retrieve(self.store, text, recipe_id=session.recipe_id)
        result = answer(text, hits, lang, self.llm)
        return Reply(result.text, known=result.known, kind="answer", **self._where(session_id))

    def _start(self, session_id: str, recipe_id: str) -> Reply:
        session = self.sessions.get(session_id)
        recipe = self.store.get_recipe(recipe_id)
        result = navigate(session, recipe, "start")
        intro = f"Let's make {recipe.title}. " if recipe else ""
        return Reply(intro + (result.text or ""), kind="navigate", **self._where(session_id))

    def _where(self, session_id: str) -> dict:
        session = self.sessions.get(session_id)
        recipe = self.store.get_recipe(session.recipe_id) if session.recipe_id else None
        return {"recipe": recipe.title if recipe else None,
                "stage": session.stage if recipe else None,
                "step": session.step if recipe else 0}

    @staticmethod
    def _which(candidates: list[tuple[str, str]]) -> str:
        names = [name for _, name in candidates]
        return "Which one do you mean: " + ", ".join(names[:-1]) + (" or " if len(names) > 1 else "") + names[-1] + "?"

    def _not_found(self) -> str:
        names = display_names()
        have = sorted({names[rid] for rid, _ in self.store.list_titles() if rid in names})
        return UNKNOWN_MESSAGES["en"] + " I can help with: " + ", ".join(have or sorted(set(names.values()))) + "."
