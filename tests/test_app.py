from fastapi.testclient import TestClient

from cookbook.app import create_app
from cookbook.assistant import Assistant
from tests.conftest import ScriptedLLM


def _client(store):
    return TestClient(create_app(Assistant(store, ScriptedLLM(classify="FIND"))))


def test_chat_returns_reply_and_progress(store):
    c = _client(store)
    body = c.post("/chat", json={"session_id": "s", "text": "dal tadka"}).json()
    assert body["known"] is True and body["recipe"] == "Dal Tadka" and body["stage"] == "preconditions"
    body = c.post("/chat", json={"session_id": "s", "text": "next"}).json()
    assert body["stage"] == "ingredients" and body["reply_text"].startswith("You will need")


def test_chat_empty_text_asks_to_repeat(store):
    body = _client(store).post("/chat", json={"session_id": "s", "text": ""}).json()
    assert body["kind"] == "repeat_request"


def test_chat_without_session_id_is_rejected(store):
    assert _client(store).post("/chat", json={"text": "hi"}).status_code == 422


def test_home_page_is_served(store):
    r = _client(store).get("/")
    assert r.status_code == 200 and "My CookBook" in r.text


class FakeVoice:
    def __init__(self, transcript="dal tadka", fail_transcribe=False, fail_speak=False):
        self.transcript, self.fail_transcribe, self.fail_speak = transcript, fail_transcribe, fail_speak
        self.heard, self.spoken = [], []

    async def transcribe(self, audio, filename, lang):
        from cookbook.voice import VoiceError
        if self.fail_transcribe:
            raise VoiceError("down")
        self.heard.append((audio, filename, lang))
        return self.transcript

    async def speak(self, text, lang):
        from cookbook.voice import VoiceError
        if self.fail_speak:
            raise VoiceError("down")
        self.spoken.append(text)
        return b"RIFFaudio"


def _voice_client(store, voice):
    return TestClient(create_app(Assistant(store, ScriptedLLM(classify="FIND")), voice=voice))


def test_ask_turns_audio_into_a_spoken_reply(store):
    import base64
    voice = FakeVoice("how do I make dal tadka")
    body = _voice_client(store, voice).post(
        "/ask?session_id=s", content=b"audio-bytes", headers={"content-type": "audio/webm;codecs=opus"}).json()
    assert body["transcript"] == "how do I make dal tadka"
    assert body["recipe"] == "Dal Tadka" and body["kind"] == "navigate"
    assert base64.b64decode(body["audio_b64"]) == b"RIFFaudio"
    assert voice.heard == [(b"audio-bytes", "audio.webm", "en")]
    assert voice.spoken == [body["reply_text"]]


def test_ask_picks_file_extension_from_content_type(store):
    voice = FakeVoice()
    _voice_client(store, voice).post("/ask?session_id=s", content=b"x", headers={"content-type": "audio/mp4"})
    assert voice.heard[0][1] == "audio.mp4"


def test_ask_with_silent_or_empty_audio_asks_to_repeat(store):
    for voice, content in [(FakeVoice(""), b"quiet"), (FakeVoice(), b"")]:
        body = _voice_client(store, voice).post("/ask?session_id=s", content=content).json()
        assert body["kind"] == "repeat_request" and "say it again" in body["reply_text"]


def test_ask_when_speech_to_text_fails_gives_friendly_text(store):
    body = _voice_client(store, FakeVoice(fail_transcribe=True)).post("/ask?session_id=s", content=b"x").json()
    assert body["kind"] == "error" and body["known"] is False and body["audio_b64"] is None


def test_ask_when_text_to_speech_fails_still_returns_text(store):
    body = _voice_client(store, FakeVoice(fail_speak=True)).post("/ask?session_id=s", content=b"x").json()
    assert body["audio_b64"] is None and body["recipe"] == "Dal Tadka"


def test_ask_and_capabilities_without_voice(store):
    c = _client(store)
    assert c.post("/ask?session_id=s", content=b"x").status_code == 503
    assert c.get("/capabilities").json() == {"voice": False}
    assert _voice_client(store, FakeVoice()).get("/capabilities").json() == {"voice": True}


def test_voice_server_is_started_and_stopped_with_the_app(store):
    events = []

    class Lifecycle(FakeVoice):
        async def __aenter__(self):
            events.append("start")
            return self

        async def __aexit__(self, *exc):
            events.append("stop")

    with TestClient(create_app(Assistant(store, ScriptedLLM()), voice=Lifecycle())):
        assert events == ["start"]
    assert events == ["start", "stop"]


def test_chat_reads_the_reply_aloud_when_asked(store):
    import base64
    voice = FakeVoice()
    body = _voice_client(store, voice).post(
        "/chat", json={"session_id": "s", "text": "dal tadka", "speak": True}).json()
    assert body["auto_next"] is True
    assert base64.b64decode(body["audio_b64"]) == b"RIFFaudio" and body["audio_mime"] == "audio/wav"
    assert voice.spoken == [body["reply_text"]]


def test_chat_stays_silent_unless_asked(store):
    voice = FakeVoice()
    body = _voice_client(store, voice).post("/chat", json={"session_id": "s", "text": "dal tadka"}).json()
    assert body["audio_b64"] is None and voice.spoken == []


def test_chat_still_replies_in_text_when_speech_fails_or_is_missing(store):
    for client in (_voice_client(store, FakeVoice(fail_speak=True)), _client(store)):
        body = client.post("/chat", json={"session_id": "s", "text": "dal tadka", "speak": True}).json()
        assert body["recipe"] == "Dal Tadka" and body["audio_b64"] is None


def test_ask_can_skip_server_speech_so_the_browser_reads_instead(store):
    voice = FakeVoice("how do I make dal tadka")
    body = _voice_client(store, voice).post("/ask?session_id=s&speak=false", content=b"x").json()
    assert body["recipe"] == "Dal Tadka" and body["audio_b64"] is None and voice.spoken == []


def test_chat_rejects_oversized_text(store):
    assert _client(store).post("/chat", json={"session_id": "s", "text": "a" * 2001}).status_code == 422


def test_ask_when_the_voice_limit_is_used_up_asks_for_a_break(store):
    from cookbook.voice import VoiceError

    class Exhausted(FakeVoice):
        async def transcribe(self, audio, filename, lang):
            raise VoiceError("Speech-to-text failed (429): rate limit reached")

    body = _voice_client(store, Exhausted()).post("/ask?session_id=s", content=b"x").json()
    assert body["reply_text"] == "Can I take a break? I am exhausted right now."
