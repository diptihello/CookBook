from __future__ import annotations

import base64
import os
import sys
from pathlib import Path
from typing import Protocol

from mcp import Client
from mcp.client.stdio import StdioServerParameters

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class VoiceError(RuntimeError):
    pass


class Voice(Protocol):
    async def transcribe(self, audio: bytes, filename: str, lang: str) -> str: ...

    async def speak(self, text: str, lang: str) -> bytes: ...


VOICE_SETTINGS = ("GROQ_API_KEY", "VOICE_TTS", "GROQ_STT_MODEL", "GROQ_TTS_MODEL", "GROQ_TTS_VOICE", "VOICE_SAPI_RATE")


def default_server() -> StdioServerParameters:
    """Start our own voice server with the same Python that runs the app.

    The MCP client only hands a child process a few safe variables, so the voice settings are passed on
    by name. On a host such as Render they come from the dashboard, not from a .env file."""
    env = {name: os.environ[name] for name in VOICE_SETTINGS if os.environ.get(name)}
    return StdioServerParameters(command=sys.executable, args=["-m", "voice_server.server"],
                                 cwd=str(PROJECT_ROOT), env=env)


def dish_vocabulary() -> str:
    """Dish names and nicknames, so the speech recogniser spells 'jeera rice' and not 'Jira rice'."""
    from cookbook.ingest.targets import TARGET_RECIPES

    words = [t.name for t in TARGET_RECIPES] + [a for t in TARGET_RECIPES for a in t.aliases]
    return "Indian cooking: " + ", ".join(dict.fromkeys(words)) + "."


class McpVoice:
    """Talks to the voice MCP server. Use `async with McpVoice() as voice:` (the app does)."""

    def __init__(self, server=None, vocabulary: str | None = None) -> None:
        self._server = server if server is not None else default_server()
        self._vocabulary = dish_vocabulary() if vocabulary is None else vocabulary
        self._client: Client | None = None

    async def __aenter__(self) -> "McpVoice":
        self._client = Client(self._server)
        await self._client.__aenter__()
        return self

    async def __aexit__(self, *exc) -> None:
        if self._client is not None:
            await self._client.__aexit__(*exc)
            self._client = None

    async def _call(self, tool: str, arguments: dict) -> str:
        if self._client is None:
            raise VoiceError("Voice server is not running.")
        try:
            result = await self._client.call_tool(tool, arguments)
        except Exception as exc:  # protocol or process trouble
            raise VoiceError(f"Voice server error: {exc}") from exc
        text = "".join(getattr(block, "text", "") for block in result.content)
        if result.is_error:
            raise VoiceError(text or f"{tool} failed")
        return text

    async def transcribe(self, audio: bytes, filename: str, lang: str) -> str:
        return (await self._call("speech_to_text", {
            "audio_b64": base64.b64encode(audio).decode("ascii"),
            "filename": filename, "language": lang, "vocabulary": self._vocabulary})).strip()

    async def speak(self, text: str, lang: str) -> bytes:
        return base64.b64decode(await self._call("text_to_speech", {"text": text, "language": lang}))
