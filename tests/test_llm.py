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


def test_rate_limit_is_retried_after_waiting():
    calls = {"n": 0}
    waits = []

    def handler(request):
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(429, headers={"retry-after": "2"}, text="slow down")
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    llm = GroqLLM(api_key="k", client=_client(handler), sleep=waits.append)
    assert llm.complete("s", "u") == "ok"
    assert calls["n"] == 3 and waits == [2.0, 2.0]


def test_rate_limit_gives_up_after_retries():
    llm = GroqLLM(api_key="k", max_retries=2, sleep=lambda s: None,
                  client=_client(lambda r: httpx.Response(429, text="no")))
    with pytest.raises(LLMError):
        llm.complete("s", "u")


def test_used_up_limit_is_told_apart_from_other_trouble():
    from cookbook.llm import LLMRateLimited

    for status, limited in ((429, True), (500, False)):
        llm = GroqLLM(api_key="k", max_retries=0, client=_client(lambda r: httpx.Response(status, text="no")))
        with pytest.raises(LLMError) as caught:
            llm.complete("s", "u")
        assert isinstance(caught.value, LLMRateLimited) is limited


def test_daily_limit_is_not_retried():
    waits = []
    llm = GroqLLM(api_key="k", sleep=waits.append, client=_client(
        lambda r: httpx.Response(429, text="Rate limit reached on requests per day (RPD): Limit 100")))
    with pytest.raises(LLMError):
        llm.complete("s", "u")
    assert waits == []
