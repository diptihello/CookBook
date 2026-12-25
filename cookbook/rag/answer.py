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
Do not calculate, scale or convert quantities, and do not suggest substitutions. If the question needs that (for example a different amount of an ingredient or a different number of servings than the recipe states), reply with exactly: UNKNOWN
Otherwise reply with a single JSON object and nothing else:
{{"answer": "<short spoken answer, at most two short sentences, in {language}>", "chunk_ids": ["<ids of the context chunks you used>"]}}
Every answer must list at least one chunk id from the context."""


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
