UNKNOWN_MESSAGES: dict[str, str] = {
    "en": "I don't know. This is not in my recipes.",
    "hi": "मुझे नहीं पता, यह मेरी रेसिपी में नहीं है।",
    "mr": "मला माहीत नाही, हे माझ्या रेसिपीमध्ये नाही.",
}

EXHAUSTED_MESSAGE = "Can I take a break? I am exhausted right now."

# Minimum similarity (0 to 1) for a retrieved chunk to count. Tuned in Phase 6.
MIN_SCORE: float = 0.40  # tuned in Phase 6: non-cooking questions score <= 0.31, real recipe questions >= 0.58

# When the cook names a dish loosely ("dal"), a recipe must score at least this to be offered,
# and recipes within FIND_CLOSE_DELTA of the best one are offered together as a choice.
FIND_MIN_SCORE: float = 0.5
FIND_CLOSE_DELTA: float = 0.08

DATA_DIR = "data"


def load_env(path: str = ".env", environ=None) -> None:
    """Load KEY=VALUE lines from a .env file into the environment.

    Values already set in the environment win. Missing file is fine.
    """
    import os
    from pathlib import Path

    env = os.environ if environ is None else environ
    file = Path(path)
    if not file.exists():
        return
    for line in file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and value and key not in env:
            env[key] = value
