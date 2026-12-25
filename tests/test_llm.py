import httpx
import pytest

from cookbook.llm import GroqLLM, LLMError


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_complete_sends_messages_and_returns_content():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers["authorization"]
        seen["body"] = request.read().decode()
        return httpx.Response(200, json={"choices": [{"message": {"content": "hello"}}]})

    llm = GroqLLM(api_key="k", model="m", client=_client(handler))
    assert llm.complete("sys", "usr") == "hello"
    assert seen["auth"] == "Bearer k"
    assert '"temperature":0' in seen["body"].replace(" ", "") and "sys" in seen["body"] and "usr" in seen["body"]


def test_error_status_raises_llm_error():
    llm = GroqLLM(api_key="k", client=_client(lambda r: httpx.Response(429, text="slow down")))
    with pytest.raises(LLMError):
        llm.complete("s", "u")


def test_missing_key_raises(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(LLMError):
        GroqLLM()
