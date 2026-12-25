"""MCP server offering speech-to-text and text-to-speech tools.

Run it with:  python -m voice_server.server   (the app starts it for you)
"""
from __future__ import annotations

import base64
import binascii
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from cookbook.config import load_env
from voice_server import engines

load_env(str(Path(__file__).resolve().parent.parent / ".env"))

mcp = MCPServer("cookbook-voice")


@mcp.tool()
def speech_to_text(audio_b64: str, filename: str = "audio.webm", language: str = "en", vocabulary: str = "") -> str:
    """Turn base64 audio (webm, mp4, wav, ogg or mp3) into text. `language` is a code such as 'en'.
    `vocabulary` is an optional comma-separated list of words that may be spoken (dish names)."""
    try:
        audio = base64.b64decode(audio_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("audio_b64 is not valid base64") from exc
    return engines.transcribe(audio, filename=filename, language=language, prompt=vocabulary)


@mcp.tool()
def text_to_speech(text: str, language: str = "en") -> str:
    """Turn text into speech. Returns the WAV audio as a base64 string."""
    return base64.b64encode(engines.synthesize(text, language)).decode("ascii")


if __name__ == "__main__":
    mcp.run()
