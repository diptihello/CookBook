"""Runs the conversations in scenarios.json against the assistant, with a fake model (no Groq calls)."""
import json
from pathlib import Path

from cookbook.assistant import Assistant
from cookbook.llm import LLMError, LLMRateLimited
from tests.conftest import ScriptedLLM

SCENARIO_FILE = Path(__file__).with_name("scenarios.json")

MODEL_KEYS = {"classify", "choose", "unknown", "general", "answer_text", "fail"}
CHECK_KEYS = {"kind", "known", "recipe", "stage", "step", "auto_next", "contains", "excludes", "model_calls"}


class Model(ScriptedLLM):
    """The scripted model, which a turn can also tell to break."""

    fail = None  # "rate_limit" | "error" | "cut_off" | "thinking"

    def set(self, settings: dict) -> None:
        unknown = set(settings) - MODEL_KEYS
        if unknown:
            raise ValueError(f"unknown model setting: {sorted(unknown)}")
        names = {"classify": "classify_reply", "choose": "choose_reply", "general": "general_reply"}
        for key, value in settings.items():
            setattr(self, names.get(key, key), value)

    def complete(self, system, user):
        if self.fail:
            self.calls.append("failed")
            if self.fail == "rate_limit":
                raise LLMRateLimited("429")
            if self.fail == "error":
                raise LLMError("boom")
            return {"cut_off": '{"answer": "%%%', "thinking": "<think>%%% let me see</think> Salt."}[self.fail]
        return super().complete(system, user)


def load() -> list[dict]:
    return json.loads(SCENARIO_FILE.read_text(encoding="utf-8"))


def run(scenario: dict, store) -> list[str]:
    """Play one conversation. Returns what went wrong, one line per problem."""
    model = Model()
    assistant = Assistant(store, model)
    problems = []
    for number, turn in enumerate(scenario["turns"], start=1):
        unknown = set(turn) - CHECK_KEYS - {"say", "model"}
        if unknown:
            raise ValueError(f"unknown expectation in '{scenario['name']}': {sorted(unknown)}")
        model.set(turn.get("model", {}))
        said = turn["say"] * 1000 if scenario.get("repeat_say") else turn["say"]
        before = len(model.calls)
        reply = assistant.handle("scenario", said)
        for key in CHECK_KEYS & set(turn):
            want = turn[key]
            if key == "contains":
                ok, got = want.lower() in reply.text.lower(), reply.text
            elif key == "excludes":
                ok, got = want.lower() not in reply.text.lower(), reply.text
            elif key == "model_calls":
                got = len(model.calls) - before
                ok = got == want
            else:
                got = getattr(reply, key)
                ok = got == want
            if not ok:
                problems.append(f"turn {number} ({turn['say']!r}): {key} expected {want!r}, got {got!r}")
    return problems
