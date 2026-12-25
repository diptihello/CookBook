from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from cookbook.assistant import Assistant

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


def create_app(assistant: Assistant) -> FastAPI:
    app = FastAPI(title="My CookBook")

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
    return create_app(Assistant(RecipeStore(DATA_DIR), GroqLLM(), light_llm=GroqLLM(model=os.environ.get("GROQ_LIGHT_MODEL") or LIGHT_GROQ_MODEL)))


def __getattr__(name: str):
    # `uvicorn cookbook.app:app` builds the real app lazily, so importing this module in tests is cheap.
    if name == "app":
        return build_default_app()
    raise AttributeError(name)
