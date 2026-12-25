UNKNOWN_MESSAGES: dict[str, str] = {
    "en": "I don't know. This is not in my recipes.",
    "hi": "मुझे नहीं पता, यह मेरी रेसिपी में नहीं है।",
    "mr": "मला माहीत नाही, हे माझ्या रेसिपीमध्ये नाही.",
}

# Minimum similarity (0 to 1) for a retrieved chunk to count. Tuned in Phase 6.
MIN_SCORE: float = 0.35

DATA_DIR = "data"
