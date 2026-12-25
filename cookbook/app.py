from __future__ import annotations

import base64
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel

from cookbook.assistant import Assistant
from cookbook.voice import Voice, VoiceError

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


class ChatRequest(BaseModel):
    session_id: str
    text: str = ""
    lang: str = "en"


class ChatResponse(BaseModel):
    reply_text: str
    known: bool
    kind: str
    recipe: str | None = None
    stage: str | None = None
    step: int = 0


class AskResponse(ChatResponse):
    transcript: str = ""
    audio_b64: str | None = None
    audio_mime: str = "audio/wav"


_AUDIO_EXTENSIONS = {"audio/webm": ".webm", "video/webm": ".webm", "audio/mp4": ".mp4", "audio/m4a": ".m4a",
                     "audio/ogg": ".ogg", "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/mpeg": ".mp3"}
VOICE_TROUBLE = "Sorry, I couldn't use the microphone just now. Please try again or type your question."


def _audio_filename(content_type: str | None) -> str:
    kind = (content_type or "").split(";")[0].strip().lower()
    return "audio" + _AUDIO_EXTENSIONS.get(kind, ".webm")


def create_app(assistant: Assistant, voice: Voice | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if voice is not None and hasattr(voice, "__aenter__"):
            async with voice:  # starts the voice MCP server, stops it on shutdown
                yield
        else:
            yield

    app = FastAPI(title="My CookBook", lifespan=lifespan)

    @app.get("/capabilities")
    def capabilities() -> dict:
        return {"voice": voice is not None}

    @app.post("/ask", response_model=AskResponse)
    async def ask(request: Request, session_id: str, lang: str = "en") -> AskResponse:
        """Voice turn: the request body is the recorded audio, the reply has text and audio."""
        if voice is None:
            raise HTTPException(status_code=503, detail="Voice is not available")
        audio = await request.body()
        transcript = ""
        if audio:
            try:
                transcript = await voice.transcribe(audio, _audio_filename(request.headers.get("content-type")), lang)
            except VoiceError:
                return AskResponse(reply_text=VOICE_TROUBLE, known=False, kind="error")
        reply = await run_in_threadpool(assistant.handle, session_id, transcript, lang)
        audio_b64 = None
        try:
            audio_b64 = base64.b64encode(await voice.speak(reply.text, lang)).decode("ascii")
        except VoiceError:
            pass  # the text reply still shows on screen
        return AskResponse(reply_text=reply.text, known=reply.known, kind=reply.kind, recipe=reply.recipe,
                           stage=reply.stage, step=reply.step, transcript=transcript, audio_b64=audio_b64)

    @app.post("/chat", response_model=ChatResponse)
    def chat(request: ChatRequest) -> ChatResponse:
        reply = assistant.handle(request.session_id, request.text, request.lang)
        return ChatResponse(reply_text=reply.text, known=reply.known, kind=reply.kind,
                            recipe=reply.recipe, stage=reply.stage, step=reply.step)

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    return app


def build_default_app() -> FastAPI:
    """The real app: stored recipes plus Groq. Started with `uvicorn cookbook.app:app`."""
    from cookbook.config import DATA_DIR, load_env
    from cookbook.ingest.store import RecipeStore
    from cookbook.llm import LIGHT_GROQ_MODEL, GroqLLM

    load_env()
    from cookbook.voice import McpVoice

    assistant = Assistant(RecipeStore(DATA_DIR), GroqLLM(),
                          light_llm=GroqLLM(model=os.environ.get("GROQ_LIGHT_MODEL") or LIGHT_GROQ_MODEL))
    return create_app(assistant, voice=McpVoice())


def __getattr__(name: str):
    # `uvicorn cookbook.app:app` builds the real app lazily, so importing this module in tests is cheap.
    if name == "app":
        return build_default_app()
    raise AttributeError(name)
