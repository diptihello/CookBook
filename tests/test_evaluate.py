from cookbook import evaluate
from cookbook.assistant import TROUBLE, Reply
from cookbook.config import EXHAUSTED_MESSAGE, UNKNOWN_MESSAGES
from cookbook.evalset import ANSWERABLE, GENERAL, OUT_OF_LIBRARY, SCALING
from cookbook.rag.answer import GENERAL_LABEL

TOTAL = len(OUT_OF_LIBRARY) + len(GENERAL) + len(ANSWERABLE) + len(SCALING)


class _Store:
    def search(self, query, k=5):
        return []


class _Assistant:
    """Says "I don't know" to everything, until its allowance of questions runs out."""

    def __init__(self, allowance=10**6, text=UNKNOWN_MESSAGES["en"], known=False):
        self.store, self.allowance, self.asked = _Store(), allowance, []
        self.text, self.known = text, known

    def handle(self, session_id, question):
        if len(self.asked) >= self.allowance:
            return Reply(EXHAUSTED_MESSAGE, known=False, kind="error")
        self.asked.append(question)
        return Reply(self.text, known=self.known)


def _run(assistant, done=None):
    return evaluate.run(assistant, done=done, pause=0)


def test_stops_when_the_allowance_is_used_up_and_counts_nothing_as_failed():
    report = _run(_Assistant(allowance=3))
    assert report.pending == TOTAL - 3 and not report.passed()
    assert not report.answer_failures and not report.scaling_failures
    assert "Not yet asked" in evaluate.render(report)


def test_a_second_run_asks_only_what_is_left():
    done = {}
    first, second = _Assistant(allowance=3), _Assistant()
    _run(first, done)
    report = _run(second, done)
    assert report.pending == 0 and len(second.asked) == TOTAL - 3
    assert not set(first.asked) & set(second.asked)


def test_model_trouble_is_left_for_next_time(monkeypatch):
    monkeypatch.setattr(evaluate, "RETRY_WAIT_SECONDS", 0)
    done = {}
    report = _run(_Assistant(text=TROUBLE), done)
    assert report.pending == TOTAL and done == {}


def test_progress_is_saved_after_every_question():
    saved = []
    evaluate.run(_Assistant(allowance=2), done={}, pause=0, save=lambda done: saved.append(len(done)))
    assert saved == [1, 2]


def test_general_questions_must_be_answered_and_labelled():
    assert len(_run(_Assistant()).general_failures) == len(GENERAL)
    unlabelled = _run(_Assistant(text="A flat spoon.", known=True))
    assert len(unlabelled.general_failures) == len(GENERAL)
    everything = " ".join(word for case in GENERAL for word in case.any_of)
    labelled = _run(_Assistant(text=GENERAL_LABEL + everything, known=True))
    assert not labelled.general_failures


def test_progress_from_another_model_or_prompt_is_not_reused(tmp_path):
    path = tmp_path / "progress.json"
    evaluate.save_progress(path, "model-a", {"q": {"text": "t", "known": True}})
    assert evaluate.load_progress(path, "model-a") == {"q": {"text": "t", "known": True}}
    assert evaluate.load_progress(path, "model-b") == {}
    assert evaluate.fingerprint("a", "s") != evaluate.fingerprint("b", "s")
