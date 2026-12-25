"""Speech engines used by the voice MCP server.

Speech-to-text: Groq's hosted Whisper (free tier). Text-to-speech: Windows' built-in
voices by default (free, offline), or Groq's Orpheus voice if VOICE_TTS=groq and its
terms are accepted in the Groq console.
"""
from __future__ import annotations

import io
import os
import re
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import httpx

GROQ_BASE = "https://api.groq.com/openai/v1"
STT_MODEL = "whisper-large-v3-turbo"
TTS_MODEL = "canopylabs/orpheus-v1-english"
GROQ_TTS_MAX_CHARS = 190  # Groq's English voice takes about 200 characters per request
SUPPORTED_TTS_LANGUAGES = {"en"}


class VoiceError(RuntimeError):
    pass


def _api_key() -> str:
    key = os.environ.get("GROQ_API_KEY", "")
    if not key:
        raise VoiceError("GROQ_API_KEY is not set (see .env.example).")
    return key


def transcribe(audio: bytes, filename: str = "audio.webm", language: str = "en",
               client: httpx.Client | None = None, prompt: str = "") -> str:
    """Audio bytes (webm, mp4, wav, ogg, mp3...) to text with Whisper."""
    if not audio:
        raise VoiceError("No audio received.")
    http = client or httpx.Client(timeout=90)
    fields = {"model": os.environ.get("GROQ_STT_MODEL") or STT_MODEL,
              "language": language, "response_format": "json", "temperature": "0"}
    if prompt.strip():
        fields["prompt"] = prompt.strip()[:800]  # spelling hints: dish names Whisper may mishear
    response = http.post(
        f"{GROQ_BASE}/audio/transcriptions",
        headers={"Authorization": f"Bearer {_api_key()}"},
        files={"file": (filename, audio)},
        data=fields,
    )
    if response.status_code >= 400:
        raise VoiceError(f"Speech-to-text failed ({response.status_code}): {response.text[:200]}")
    return response.json().get("text", "").strip()


def split_sentences(text: str, max_len: int = GROQ_TTS_MAX_CHARS) -> list[str]:
    """Break text into pieces of at most max_len characters, preferring sentence ends."""
    sentences = re.split(r"(?<=[.!?;:])\s+", " ".join(text.split()))
    pieces: list[str] = []
    current = ""
    for sentence in sentences:
        while len(sentence) > max_len:  # one very long sentence: cut at a space
            cut = sentence.rfind(" ", 0, max_len)
            cut = cut if cut > 0 else max_len
            head, sentence = sentence[:cut], sentence[cut:].strip()
            if current:
                pieces.append(current)
                current = ""
            pieces.append(head)
        if not sentence:
            continue
        if current and len(current) + 1 + len(sentence) > max_len:
            pieces.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        pieces.append(current)
    return pieces


def merge_wavs(parts: list[bytes]) -> bytes:
    """Join WAV files with the same format into one."""
    if len(parts) == 1:
        return parts[0]
    out = io.BytesIO()
    writer = None
    for part in parts:
        with wave.open(io.BytesIO(part)) as reader:
            if writer is None:
                writer = wave.open(out, "wb")
                writer.setparams(reader.getparams())
            writer.writeframes(reader.readframes(reader.getnframes()))
    if writer is None:
        raise VoiceError("Nothing to merge.")
    writer.close()
    return out.getvalue()


_SAPI_SCRIPT = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$name = $env:VOICE_SAPI_VOICE
if ($name) { try { $s.SelectVoice($name) } catch { } }
$s.Rate = [int]$env:VOICE_SAPI_RATE
$s.SetOutputToWaveFile($env:VOICE_OUT)
$s.Speak($env:VOICE_TEXT)
$s.Dispose()
"""


def synthesize_sapi(text: str) -> bytes:
    """Speak with a built-in Windows voice. Text goes in through the environment, never the command line."""
    if sys.platform != "win32":
        raise VoiceError("The built-in voice engine only works on Windows. Set VOICE_TTS=groq.")
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "speech.wav"
        env = {**os.environ, "VOICE_TEXT": text, "VOICE_OUT": str(out),
               "VOICE_SAPI_RATE": os.environ.get("VOICE_SAPI_RATE", "-1")}
        env.setdefault("VOICE_SAPI_VOICE", "Microsoft Zira Desktop")
        try:
            done = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", _SAPI_SCRIPT],
                env=env, capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise VoiceError(f"Windows speech failed: {exc}") from exc
        if done.returncode != 0 or not out.exists():
            raise VoiceError(f"Windows speech failed: {done.stderr.strip()[:200]}")
        return out.read_bytes()


def synthesize_groq(text: str, client: httpx.Client | None = None) -> bytes:
    http = client or httpx.Client(timeout=90)
    parts = []
    for piece in split_sentences(text):
        response = http.post(
            f"{GROQ_BASE}/audio/speech",
            headers={"Authorization": f"Bearer {_api_key()}"},
            json={"model": os.environ.get("GROQ_TTS_MODEL") or TTS_MODEL, "input": piece,
                  "voice": os.environ.get("GROQ_TTS_VOICE", "autumn"), "response_format": "wav"},
        )
        if response.status_code >= 400:
            raise VoiceError(f"Groq text-to-speech failed ({response.status_code}): {response.text[:200]}")
        parts.append(response.content)
    if not parts:
        raise VoiceError("Nothing to say.")
    return merge_wavs(parts)


def synthesize(text: str, language: str = "en") -> bytes:
    """Text to WAV bytes. Only English for now (Hindi and Marathi come later)."""
    if language not in SUPPORTED_TTS_LANGUAGES:
        raise VoiceError(f"Spoken replies in '{language}' are not available yet.")
    if not text.strip():
        raise VoiceError("Nothing to say.")
    engine = os.environ.get("VOICE_TTS", "sapi").lower()
    return synthesize_groq(text) if engine == "groq" else synthesize_sapi(text)
