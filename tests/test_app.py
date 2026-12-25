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
