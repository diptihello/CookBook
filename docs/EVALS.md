# Checking the app

| Check | Command | Uses Groq? | What it tells you |
|---|---|---|---|
| All tests, including edge cases | `.venv\Scripts\python -m pytest -m "not live"` | No | The app's logic behaves |
| Edge-case conversations only | `.venv\Scripts\python -m pytest tests/test_scenarios.py` | No | The same, for conversations |
| Live eval | `.venv\Scripts\python -m cookbook.evaluate` | Yes | The real model's answers are right |

## Add an edge case

Add one line to `tests/scenarios.json`: a name and the turns of a conversation.

    {"name": "next with no recipe", "turns": [{"say": "next", "known": false, "contains": "which recipe"}]}

Each turn has `say`, and any of these expectations: `kind`, `known`, `recipe`, `stage`, `step`,
`auto_next`, `contains`, `excludes`, `model_calls`.

The model is a fake. Use `"model"` to say what it does from that turn on: `classify` ("FIND" or
"QUESTION"), `unknown` (true: it cannot answer from the recipes), `general` (its general answer),
`fail` ("rate_limit", "error", "cut_off" or "thinking"; `null` to recover).

The recipes in these conversations are the small made-up ones in `tests/conftest.py`.

## Live eval

It asks 65 questions, which is more than one day's free allowance. It stops when the allowance
runs out and saves the replies in `data/eval_progress.json`. Run it again later to ask the rest.
The report is written to `docs/PHASE6_RESULTS.md`. Changing a model or a prompt starts it over;
so does deleting the progress file (do that after changing other code).

To try another model, set `GROQ_MODEL` in `.env` and run it again.
