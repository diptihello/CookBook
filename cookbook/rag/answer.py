from __future__ import annotations

import json
import re
from dataclasses import dataclass

from cookbook.config import UNKNOWN_MESSAGES
from cookbook.llm import LLMClient
from cookbook.models import Chunk

LANGUAGE_NAMES = {"en": "English", "hi": "Hindi", "mr": "Marathi"}

SYSTEM_PROMPT = """You are a cooking helper for someone who does not know recipes.
Answer ONLY from the recipe context given by the user. Never use outside knowledge.
If the context does not contain the answer, reply with exactly: UNKNOWN
You may scale quantities in proportion, but only using amounts stated in the context: work out the ratio between the amount the cook has and the recipe's amount for that same ingredient, then multiply the other recipe amounts by it. You may convert between grams and kilograms or millilitres and litres. Keep the answer short but state the scaled amounts and the base amount you scaled from, for example "Your carrots are 4 times the recipe's 500 grams, so use 2 cups sugar." Do not convert between weight and volume, do not scale if the amount to scale from is not stated in the context; in those cases reply with exactly: UNKNOWN
Substitutions: if the context itself names an alternative (for example "ghee (or oil or butter)" or "use curd or lemon juice"), answer yes and say which alternatives the recipe lists. Never suggest a substitute that the context does not name; if the context does not name one, reply with exactly: UNKNOWN
Otherwise reply with a single JSON object and nothing else:
{{"answer": "<short spoken answer, at most three short sentences, in {language}>", "chunk_ids": ["<ids of the context chunks you used>"]}}
Every answer must list at least one chunk id from the context."""


GENERAL_PROMPT = """You are a kitchen helper for someone who does not know cooking. The recipes are Indian home cooking, so explain words in that sense (for example, tempering means a tadka).
Answer general questions about food and the kitchen from your own knowledge: what a tool, ingredient or cooking word is, what it is used for, or how a basic technique is done. This includes anything mentioned in the current recipe, if one is given.
Reply with exactly UNKNOWN if the question is about anything else, asks how to make a dish, asks for the amounts, times, steps, calories or health effects of a particular dish, asks for medical or allergy advice, or asks whether one ingredient or method can replace another.
Otherwise reply with the spoken answer only: plain text, at most three short sentences, in {language}."""

GENERAL_LABEL = "This isn't from your recipes. "


@dataclass
class Answer:
    text: str
    chunk_ids: list[str]
    known: bool


def _unknown(lang: str) -> Answer:
    return Answer(UNKNOWN_MESSAGES.get(lang, UNKNOWN_MESSAGES["en"]), [], False)


def answer(question_en: str, hits: list[tuple[Chunk, float]], lang: str, llm: LLMClient) -> Answer:
    if not hits:
        return _unknown(lang)

    context = "\n".join(f"[{chunk.id}] {chunk.text}" for chunk, _ in hits)
    system = SYSTEM_PROMPT.format(language=LANGUAGE_NAMES.get(lang, "English"))
    raw = llm.complete(system, f"Recipe context:\n{context}\n\nQuestion: {question_en}")

    parsed = _parse(raw)
    if parsed is None:
        return _unknown(lang)
    text, chunk_ids = parsed
    allowed = {chunk.id for chunk, _ in hits}
    if not text or not chunk_ids or any(cid not in allowed for cid in chunk_ids):
        return _unknown(lang)
    return Answer(text, chunk_ids, True)


def _parse(raw: str) -> tuple[str, list[str]] | None:
    stripped = raw.strip()
    if stripped.upper().startswith("UNKNOWN"):
        return None
    match = re.search(r"\{.*\}", stripped, re.S)  # tolerate code fences or chatter around the JSON
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    text = data.get("answer")
    ids = data.get("chunk_ids")
    if not isinstance(text, str) or not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        return None
    if text.strip().upper().startswith("UNKNOWN"):
        return None
    return text.strip(), ids


def general_answer(question_en: str, recipe_text: str, lang: str, llm: LLMClient) -> Answer:
    """For questions the recipes cannot answer, such as "what is a rice paddle?". Clearly labelled."""
    context = f"Current recipe:\n{recipe_text}\n\n" if recipe_text else ""
    system = GENERAL_PROMPT.format(language=LANGUAGE_NAMES.get(lang, "English"))
    text = llm.complete(system, f"{context}Question: {question_en}").strip()
    # Only plain speech is read aloud: not data, code or a model's "thinking".
    if not text or text.upper().startswith("UNKNOWN") or text.startswith(("{", "[", "<", "```")):
        return _unknown(lang)
    return Answer(GENERAL_LABEL + text, [], True)
