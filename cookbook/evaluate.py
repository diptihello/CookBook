"""Run the Phase 6 quality check against the real recipes and the real LLM:  python -m cookbook.evaluate

Prints a report and saves it to docs/PHASE6_RESULTS.md. Needs GROQ_API_KEY in .env.
"""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from cookbook.assistant import TROUBLE, Assistant
from cookbook.evalset import ANSWERABLE, OUT_OF_LIBRARY, SCALING

PAUSE_SECONDS = 1.0       # keeps us under the free tier's rate limit
RETRY_WAIT_SECONDS = 20


@dataclass
class Report:
    out_failures: list[tuple[str, str]] = field(default_factory=list)
    answer_failures: list[tuple[str, str]] = field(default_factory=list)
    scaling_failures: list[tuple[str, str]] = field(default_factory=list)
    retrieval_misses: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)

    def passed(self) -> bool:
        n = self.counts
        retrieval_ok = (n["answerable"] - len(self.retrieval_misses)) / n["answerable"] >= 0.90
        return not self.out_failures and not self.scaling_failures and not self.answer_failures and retrieval_ok


def _ask(assistant: Assistant, n: int, question: str):
    reply = assistant.handle(f"eval-{n}", question)
    if reply.text == TROUBLE:  # rate limit: wait once, then try again
        time.sleep(RETRY_WAIT_SECONDS)
        reply = assistant.handle(f"eval-{n}-retry", question)
    time.sleep(PAUSE_SECONDS)
    return reply


def _has(text: str, options: tuple[str, ...]) -> bool:
    low = " ".join(text.lower().split())  # the model sometimes writes a non-breaking space between "1" and "cup"
    return not options or any(o.lower() in low for o in options)


def run(assistant: Assistant) -> Report:
    report = Report(counts={"out": len(OUT_OF_LIBRARY), "answerable": len(ANSWERABLE), "scaling": len(SCALING)})
    n = 0
    for q in OUT_OF_LIBRARY:
        n += 1
        reply = _ask(assistant, n, q)
        if reply.known:
            report.out_failures.append((q, reply.text))
    for item in ANSWERABLE:
        n += 1
        hits = assistant.store.search(item.question, k=5)
        if item.recipe_id not in {c.recipe_id for c, _ in hits}:
            report.retrieval_misses.append(item.question)
        reply = _ask(assistant, n, item.question)
        if not reply.known or not _has(reply.text, item.any_of):
            report.answer_failures.append((item.question, reply.text))
    for item in SCALING:
        n += 1
        reply = _ask(assistant, n, item.question)
        if not reply.known or not _has(reply.text, item.any_of):
            report.scaling_failures.append((item.question, reply.text))
    return report


def render(report: Report) -> str:
    c = report.counts
    lines = [
        "# Phase 6 results (English)", "",
        f"- Out-of-library questions that got \"I don't know\": {c['out'] - len(report.out_failures)} of {c['out']} (must be all)",
        f"- Answerable questions found in the right recipe: {c['answerable'] - len(report.retrieval_misses)} of {c['answerable']} (must be at least 90%)",
        f"- Answerable questions answered correctly: {c['answerable'] - len(report.answer_failures)} of {c['answerable']}",
        f"- Hand-checked scaling questions correct: {c['scaling'] - len(report.scaling_failures)} of {c['scaling']}",
        f"- **Gate: {'PASSED' if report.passed() else 'NOT PASSED'}**", "",
    ]
    for title, rows in (("Out-of-library questions that were answered", report.out_failures),
                        ("Answerable questions that failed", report.answer_failures),
                        ("Scaling questions that failed", report.scaling_failures)):
        if rows:
            lines += [f"## {title}", ""] + [f"- {q}\n  - app said: {a}" for q, a in rows] + [""]
    if report.retrieval_misses:
        lines += ["## Questions whose recipe was not in the top 5 results", ""] + [f"- {q}" for q in report.retrieval_misses] + [""]
    return "\n".join(lines)


def main() -> None:
    from cookbook.config import DATA_DIR, load_env
    from cookbook.ingest.store import RecipeStore
    from cookbook.llm import LIGHT_GROQ_MODEL, GroqLLM

    load_env()
    assistant = Assistant(RecipeStore(DATA_DIR), GroqLLM(), light_llm=GroqLLM(model=LIGHT_GROQ_MODEL))
    text = render(run(assistant))
    out = Path(__file__).resolve().parent.parent / "docs" / "PHASE6_RESULTS.md"
    out.write_text(text, encoding="utf-8")
    sys.stdout.buffer.write((text + f"\n(saved to {out})\n").encode("utf-8"))


if __name__ == "__main__":
    main()
