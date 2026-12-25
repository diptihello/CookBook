import io
import sys
import wave

import httpx
import pytest

from voice_server import engines
from voice_server.engines import VoiceError, merge_wavs, split_sentences, synthesize, transcribe


def _wav(seconds=0.1, rate=8000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * seconds))
    return buf.getvalue()


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_split_sentences_respects_max_length_and_keeps_all_words():
    text = "Rinse the rice. " * 30 + "Then " + "word " * 100
    pieces = split_sentences(text, max_len=60)
    assert all(len(p) <= 60 for p in pieces)
    assert " ".join(" ".join(pieces).split()) == " ".join(text.split())


def test_split_sentences_short_text_is_one_piece():
    assert split_sentences("Hello there. Stir well.") == ["Hello there. Stir well."]


def test_merge_wavs_adds_durations():
    merged = merge_wavs([_wav(0.1), _wav(0.2)])
    with wave.open(io.BytesIO(merged)) as w:
        assert abs(w.getnframes() / w.getframerate() - 0.3) < 0.001


def test_transcribe_sends_audio_model_and_language(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    seen = {}

    def handler(request):
        seen["auth"] = request.headers["authorization"]
        seen["body"] = request.read()
        return httpx.Response(200, json={"text": " how do I make dal "})

    assert transcribe(b"audio-bytes", "clip.webm", "en", client=_client(handler)) == "how do I make dal"
    assert seen["auth"] == "Bearer k"
    assert b"whisper-large-v3-turbo" in seen["body"] and b"clip.webm" in seen["body"] and b"audio-bytes" in seen["body"]


def test_transcribe_errors_and_empty_audio(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    with pytest.raises(VoiceError):
        transcribe(b"", client=_client(lambda r: httpx.Response(200, json={"text": "x"})))
    with pytest.raises(VoiceError):
        transcribe(b"x", client=_client(lambda r: httpx.Response(400, text="bad audio")))


def test_transcribe_without_key_raises(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(VoiceError):
        transcribe(b"x", client=_client(lambda r: httpx.Response(200, json={"text": "x"})))


def test_synthesize_groq_chunks_long_text_and_merges(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    inputs = []

    def handler(request):
        inputs.append(request.read())
        return httpx.Response(200, content=_wav(0.1))

    out = engines.synthesize_groq("One sentence here. " * 30, client=_client(handler))
    assert len(inputs) > 1
    with wave.open(io.BytesIO(out)) as w:
        assert abs(w.getnframes() / w.getframerate() - 0.1 * len(inputs)) < 0.01


def test_synthesize_groq_terms_not_accepted_gives_clear_error(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    with pytest.raises(VoiceError, match="400"):
        engines.synthesize_groq("Hello.", client=_client(lambda r: httpx.Response(400, text="terms acceptance")))


@pytest.mark.parametrize("language", ["hi", "mr", "fr"])
def test_synthesize_other_languages_not_available_yet(language):
    with pytest.raises(VoiceError, match="not available"):
        synthesize("namaste", language)


def test_synthesize_empty_text_raises():
    with pytest.raises(VoiceError):
        synthesize("   ", "en")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows voices only")
def test_synthesize_with_windows_voice_returns_wav(monkeypatch):
    monkeypatch.delenv("VOICE_TTS", raising=False)
    out = synthesize("Rinse the rice. It's 5 o'clock; \"quotes\" and $dollars are safe.", "en")
    assert out[:4] == b"RIFF"
    with wave.open(io.BytesIO(out)) as w:
        assert w.getnframes() / w.getframerate() > 1.0


def test_transcribe_sends_vocabulary_prompt_only_when_given(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "k")
    bodies = []

    def handler(request):
        bodies.append(request.read())
        return httpx.Response(200, json={"text": "ok"})

    transcribe(b"a", client=_client(handler), prompt="Indian cooking: jeera rice")
    transcribe(b"a", client=_client(handler))
    assert b"jeera rice" in bodies[0] and b'name="prompt"' in bodies[0]
    assert b'name="prompt"' not in bodies[1]
