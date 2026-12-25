from __future__ import annotations

import os
from typing import Protocol

import httpx

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"  # override with GROQ_MODEL in .env


class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


class LLMError(RuntimeError):
    pass


class GroqLLM:
    """Chat completion through Groq's OpenAI-style API. Temperature 0 for steady answers."""

    def __init__(self, api_key: str | None = None, model: str | None = None,
                 client: httpx.Client | None = None) -> None:
        self.api_key = api_key or os.environ.get("GROQ_API_KEY", "")
        self.model = model or os.environ.get("GROQ_MODEL") or DEFAULT_GROQ_MODEL
        if not self.api_key:
            raise LLMError("GROQ_API_KEY is not set. Put it in .env (see .env.example).")
        self._client = client or httpx.Client(timeout=60)

    def complete(self, system: str, user: str) -> str:
        response = self._client.post(
            GROQ_URL,
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            },
        )
        if response.status_code >= 400:
            raise LLMError(f"Groq returned {response.status_code}: {response.text[:200]}")
        try:
            return response.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, ValueError) as exc:
            raise LLMError("Unexpected response from Groq") from exc
