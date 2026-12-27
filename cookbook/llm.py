from __future__ import annotations

import os
import time
from typing import Protocol

import httpx

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"  # override with GROQ_MODEL in .env
LIGHT_GROQ_MODEL = "openai/gpt-oss-20b"  # quick calls; override with GROQ_LIGHT_MODEL in .env


class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class LLMError(RuntimeError):
    pass


class LLMRateLimited(LLMError):
    """The allowance is used up (HTTP 429)."""


class GroqLLM:
    """Chat completion through Groq's OpenAI-style API. Temperature 0 for steady answers."""

    def __init__(self, api_key: str | None = None, model: str | None = None,
                 client: httpx.Client | None = None, max_retries: int = 3,
                 sleep=time.sleep) -> None:
        self.api_key = api_key or os.environ.get("GROQ_API_KEY", "")
        self.model = model or os.environ.get("GROQ_MODEL") or DEFAULT_GROQ_MODEL
        if not self.api_key:
            raise LLMError("GROQ_API_KEY is not set. Put it in .env (see .env.example).")
        self.max_retries = max_retries
        self._sleep = sleep
        self._client = client or httpx.Client(timeout=60)

    def complete(self, system: str, user: str) -> str:
        payload = {
            "model": self.model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        for attempt in range(self.max_retries + 1):
            try:
                response = self._client.post(
                    GROQ_URL, headers={"Authorization": f"Bearer {self.api_key}"}, json=payload)
            except httpx.HTTPError as exc:
                raise LLMError(f"Could not reach Groq: {exc}") from exc
            if response.status_code == 429 and attempt < self.max_retries and "per day" not in response.text:
                self._sleep(_retry_delay(response, attempt))  # free tier: wait and try again
                continue
            break
        if response.status_code == 429:
            raise LLMRateLimited(f"Groq returned 429: {response.text[:200]}")
        if response.status_code >= 400:
            raise LLMError(f"Groq returned {response.status_code}: {response.text[:200]}")
        try:
            return response.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, ValueError) as exc:
            raise LLMError("Unexpected response from Groq") from exc


def _retry_delay(response: httpx.Response, attempt: int) -> float:
    try:
        return min(max(float(response.headers.get("retry-after", "")), 1.0), 30.0)
    except ValueError:
        return min(2.0 * (attempt + 1), 10.0)
