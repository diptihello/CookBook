"""Run the Phase 6 quality check against the real recipes and the real LLM:  python -m cookbook.evaluate

Prints a report and saves it to docs/PHASE6_RESULTS.md. Needs GROQ_API_KEY in .env.
The free plan allows fewer requests a day than a full run needs, so replies are saved in
data/eval_progress.json: run it again later and only the questions still left are asked.
Delete that file to start over.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from cookbook.assistant import TROUBLE, Assistant
from cookbook.config import EXHAUSTED_MESSAGE
from cookbook.evalset import ANSWERABLE, GENERAL, OUT_OF_LIBRARY, SCALING
from cookbook.rag.answer import GENERAL_LABEL, GENERAL_PROMPT, SYSTEM_PROMPT

PAUSE_SECONDS = 1.0       # keeps us under the free tier's rate limit
RETRY_WAIT_SECONDS = 20


@dataclass
class Report:
    out_failures: list[tuple[str, str]] = field(default_factory=list)
    answer_failures: list[tuple[str, str]] = field(default_factory=list)
    scaling_failures: list[tuple[str, str]] = field(default_factory=list)
    retrieval_misses: list[str] = field(default_factory=list)
    general_failures: list[tuple[str, str]] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    pending: int = 0  # questions not asked yet, because the allowance ran out

    def passed(self) -> bool:
        n = self.counts
        retrieval_ok = (n["answerable"] - len(self.retrieval_misses)) / n["answerable"] >= 0.90
        failed = self.out_failures or self.scaling_failures or self.answer_failures or self.general_failures
        return not self.pending and not failed and retrieval_ok


def _has(text: str, options: tuple[str, ...]) -> bool:
    low = " ".join(text.lower().split())  # the model sometimes writes a non-breaking space between "1" and "cup"
    return not options or any(o.lower() in low for o in options)


def run(assistant: Assistant, done: dict | None = None, save=None, pause: float = PAUSE_SECONDS) -> Report:
    """Ask every question not already in `done` (question -> reply), then judge all the replies."""
    done = {} if done is None else done
    report = Report(counts={"out": len(OUT_OF_LIBRARY), "answerable": len(ANSWERABLE),
                            "scaling": len(SCALING), "general": len(GENERAL)})
    questions = list(OUT_OF_LIBRARY) + [item.question for item in (*GENERAL, *ANSWERABLE, *SCALING)]
    for number, question in enumerate(questions, start=1):
        if question in done:
            continue
        reply = assistant.handle(f"eval-{number}", question)
        if reply.text == TROUBLE:  # a passing problem: wait once, then try again
            time.sleep(RETRY_WAIT_SECONDS)
            reply = assistant.handle(f"eval-{number}-retry", question)
        if reply.text == EXHAUSTED_MESSAGE:
            break
        if reply.text != TROUBLE:
            done[question] = {"text": reply.text, "known": reply.known}
            if save:
                save(done)
            time.sleep(pause)
    report.pending = sum(q not in done for q in questions)

    for question in OUT_OF_LIBRARY:
        if question in done and done[question]["known"]:
            report.out_failures.append((question, done[question]["text"]))
    for item in GENERAL:
        got = done.get(item.question)
        if got and not (got["known"] and got["text"].startswith(GENERAL_LABEL)
                        and _has(got["text"][len(GENERAL_LABEL):], item.any_of)):
            report.general_failures.append((item.question, got["text"]))
    for item in ANSWERABLE:
        if item.recipe_id not in {c.recipe_id for c, _ in assistant.store.search(item.question, k=5)}:
            report.retrieval_misses.append(item.question)
    for items, failures in ((ANSWERABLE, report.answer_failures), (SCALING, report.scaling_failures)):
        for item in items:
            got = done.get(item.question)
            if got and not (got["known"] and _has(got["text"], item.any_of)):
                failures.append((item.question, got["text"]))
    return report


def fingerprint(model: str, light_model: str) -> str:
    """Replies are only reused if the models and the prompts are still the same."""
    parts = "\n".join((model, light_model, SYSTEM_PROMPT, GENERAL_PROMPT))
    return hashlib.sha256(parts.encode("utf-8")).hexdigest()[:16]


def load_progress(path: Path, key: str) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data["replies"] if data.get("key") == key else {}


def save_progress(path: Path, key: str, replies: dict) -> None:
    Path(path).write_text(json.dumps({"key": key, "replies": replies}, indent=1), encoding="utf-8")


def render(report: Report) -> str:
    c = report.counts
    lines = [
        "# Phase 6 results (English)", "",
        *([f"- Not yet asked: {report.pending} (run again when the allowance resets; counts below are only final then)"]
          if report.pending else []),
        f"- General questions answered and labelled: {c['general'] - len(report.general_failures)} of {c['general']}",
        f"- Out-of-library questions that got \"I don't know\": {c['out'] - len(report.out_failures)} of {c['out']} (must be all)",
        f"- Answerable questions found in the right recipe: {c['answerable'] - len(report.retrieval_misses)} of {c['answerable']} (must be at least 90%)",
        f"- Answerable questions answered correctly: {c['answerable'] - len(report.answer_failures)} of {c['answerable']}",
        f"- Hand-checked scaling questions correct: {c['scaling'] - len(report.scaling_failures)} of {c['scaling']}",
        f"- **Gate: {'PASSED' if report.passed() else 'NOT PASSED'}**", "",
    ]
    for title, rows in (("Out-of-library questions that were answered", report.out_failures),
                        ("General questions that failed", report.general_failures),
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
    llm, light = GroqLLM(), GroqLLM(model=LIGHT_GROQ_MODEL)
    assistant = Assistant(RecipeStore(DATA_DIR), llm, light_llm=light)
    progress, key = Path(DATA_DIR) / "eval_progress.json", fingerprint(llm.model, light.model)
    done = load_progress(progress, key)
    text = render(run(assistant, done=done, save=lambda replies: save_progress(progress, key, replies)))
    out = Path(__file__).resolve().parent.parent / "docs" / "PHASE6_RESULTS.md"
    out.write_text(text, encoding="utf-8")
    sys.stdout.buffer.write((text + f"\n(saved to {out})\n").encode("utf-8"))


if __name__ == "__main__":
    main()
