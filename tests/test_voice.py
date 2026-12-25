import base64
import sys

import pytest

from cookbook.voice import McpVoice, VoiceError
from voice_server import engines, server

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def stub_engines(monkeypatch):
    calls = {}

    def fake_transcribe(audio, filename="audio.webm", language="en", prompt=""):
        calls["stt"] = (audio, filename, language)
        calls["prompt"] = prompt
        return "  how do I make dal  "

    def fake_synthesize(text, language="en"):
        calls["tts"] = (text, language)
        if language != "en":
            raise engines.VoiceError("not available")
        return b"RIFFfakewav"

    monkeypatch.setattr(engines, "transcribe", fake_transcribe)
    monkeypatch.setattr(engines, "synthesize", fake_synthesize)
    return calls


async def test_server_lists_both_tools():
    async with McpVoice(server=server.mcp) as voice:
        tools = await voice._client.list_tools()
        assert {t.name for t in tools.tools} == {"speech_to_text", "text_to_speech"}


async def test_transcribe_passes_audio_filename_and_language(stub_engines):
    async with McpVoice(server=server.mcp) as voice:
        text = await voice.transcribe(b"\x01\x02audio", "clip.webm", "en")
    assert text == "how do I make dal"
    assert stub_engines["stt"] == (b"\x01\x02audio", "clip.webm", "en")


async def test_speak_returns_decoded_audio(stub_engines):
    async with McpVoice(server=server.mcp) as voice:
        assert await voice.speak("Hello", "en") == b"RIFFfakewav"
    assert stub_engines["tts"] == ("Hello", "en")


async def test_unsupported_language_becomes_voice_error(stub_engines):
    async with McpVoice(server=server.mcp) as voice:
        with pytest.raises(VoiceError):
            await voice.speak("namaste", "hi")


async def test_invalid_base64_becomes_voice_error():
    async with McpVoice(server=server.mcp) as voice:
        with pytest.raises(VoiceError):
            await voice._call("speech_to_text", {"audio_b64": "!!!not base64!!!"})


async def test_using_before_start_raises():
    with pytest.raises(VoiceError):
        await McpVoice(server=server.mcp).speak("x", "en")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows voices only")
async def test_real_server_process_speaks_english(monkeypatch):
    monkeypatch.delenv("VOICE_TTS", raising=False)
    async with McpVoice() as voice:  # starts python -m voice_server.server
        wav = await voice.speak("Stir well.", "en")
    assert wav[:4] == b"RIFF" and len(wav) > 1000


async def test_dish_names_are_sent_to_the_recogniser_as_a_hint(stub_engines):
    async with McpVoice(server=server.mcp) as voice:
        await voice.transcribe(b"x", "a.webm", "en")
    assert "jeera rice" in stub_engines["prompt"].lower() and "Dal Tadka" in stub_engines["prompt"]


async def test_custom_vocabulary_is_used(stub_engines):
    async with McpVoice(server=server.mcp, vocabulary="only these words") as voice:
        await voice.transcribe(b"x", "a.webm", "en")
    assert stub_engines["prompt"] == "only these words"


def test_voice_settings_reach_the_voice_server_process(monkeypatch):
    from cookbook.voice import default_server
    monkeypatch.setenv("GROQ_API_KEY", "k-from-dashboard")
    monkeypatch.setenv("VOICE_TTS", "groq")
    monkeypatch.delenv("GROQ_TTS_VOICE", raising=False)
    env = default_server().env
    assert env["GROQ_API_KEY"] == "k-from-dashboard" and env["VOICE_TTS"] == "groq"
    assert "GROQ_TTS_VOICE" not in env
