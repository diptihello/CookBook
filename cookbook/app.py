from __future__ import annotations

import asyncio
import base64
import os
from urllib.parse import parse_qs
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from cookbook import auth
from cookbook.assistant import Assistant
from cookbook.config import EXHAUSTED_MESSAGE
from cookbook.voice import Voice, VoiceError

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


class ChatRequest(BaseModel):
    session_id: str
    text: str = Field("", max_length=2000)
    lang: str = "en"
    speak: bool = False  # also send the reply as audio


class ChatResponse(BaseModel):
    reply_text: str
    known: bool
    kind: str
    recipe: str | None = None
    stage: str | None = None
    step: int = 0
    auto_next: bool = False
    audio_b64: str | None = None
    audio_mime: str = "audio/wav"


class AskResponse(ChatResponse):
    transcript: str = ""


_AUDIO_EXTENSIONS = {"audio/webm": ".webm", "video/webm": ".webm", "audio/mp4": ".mp4", "audio/m4a": ".m4a",
                     "audio/ogg": ".ogg", "audio/wav": ".wav", "audio/x-wav": ".wav", "audio/mpeg": ".mp3"}
VOICE_TROUBLE = "Sorry, I couldn't use the microphone just now. Please try again or type your question."


def _audio_filename(content_type: str | None) -> str:
    kind = (content_type or "").split(";")[0].strip().lower()
    return "audio" + _AUDIO_EXTENSIONS.get(kind, ".webm")


LOGIN_BODY_LIMIT = 4096


async def _read_small_body(request: Request, limit: int) -> bytes | None:
    """The request body, or None if it is bigger than `limit` (also when no length is declared)."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        return None
    data = b""
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            return None
    return data


def resolve_access_code(environ=None) -> str | None:
    """The access code from the environment. With REQUIRE_ACCESS_CODE=1 (set by run_phone.bat) a
    missing or weak code stops the app from starting, instead of silently running open."""
    env = os.environ if environ is None else environ
    code = (env.get("APP_ACCESS_CODE") or "").strip() or None
    if env.get("REQUIRE_ACCESS_CODE") == "1" and (code is None or not auth.is_strong_enough(code)):
        raise RuntimeError(f"APP_ACCESS_CODE must be set in .env to a random code of at least "
                           f"{auth.MIN_CODE_LENGTH} characters (with at least {auth.MIN_DISTINCT_CHARACTERS} "
                           "different ones) before the app is shared. Refusing to start without it.")
    return code


def create_app(assistant: Assistant, voice: Voice | None = None, access_code: str | None = None,
               guess_gate: auth.GuessGate | None = None,
               failure_delay: float = auth.FAILURE_DELAY_SECONDS) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if voice is not None and hasattr(voice, "__aenter__"):
            async with voice:  # starts the voice MCP server, stops it on shutdown
                yield
        else:
            yield

    app = FastAPI(title="My CookBook", lifespan=lifespan)
    # One cap on guessing for the whole app (addresses can be faked through a tunnel).
    gate = guess_gate or auth.GuessGate()

    @app.middleware("http")
    async def reject_malformed_host(request: Request, call_next):
        # request.url is rebuilt from the Host header, so a crafted one must never get further.
        if any(ch in request.headers.get("host", "") for ch in "/?#@\\ "):
            return JSONResponse({"detail": "Bad Host header"}, status_code=400)
        return await call_next(request)

    if access_code:
        @app.middleware("http")
        async def require_access_code(request: Request, call_next):
            path = request.scope["path"]  # the path the router will use, not one rebuilt from Host
            if path in auth.PUBLIC_PATHS or auth.is_authorised(access_code, request.cookies.get(auth.COOKIE_NAME)):
                return await call_next(request)
            if request.method == "GET" and path in ("/", "/sw.js"):
                return RedirectResponse("/login", status_code=303)
            return JSONResponse({"detail": "Access code required"}, status_code=401)

    def _login_page(error: str = "", status_code: int = 200) -> HTMLResponse:
        message = f'<p class="error" role="alert">{error}</p>' if error else ""
        return HTMLResponse(auth.LOGIN_PAGE.replace("%ERROR%", message), status_code=status_code)

    @app.get("/login")
    def login_form() -> HTMLResponse:
        return _login_page()

    @app.post("/login")
    async def login(request: Request):
        if not access_code:
            return RedirectResponse("/", status_code=303)
        body = await _read_small_body(request, LOGIN_BODY_LIMIT)
        if body is None:
            return _login_page("That request was too large.", 413)
        attempt = parse_qs(body.decode("utf-8", "replace")).get("code", [""])[0]
        # The right code is always accepted at once, so strangers cannot use up the capacity the
        # owner needs. Only wrong guesses are slowed and capped. What really protects the app is the
        # code itself: it has to be long and random (see auth.is_strong_enough).
        if not auth.code_matches(access_code, attempt):
            if not gate.try_enter():  # too many wrong guesses being handled already
                return _login_page("Too many tries at once. Please wait a moment and try again.", 429)
            try:
                await asyncio.sleep(failure_delay)  # keeps the slot busy: wrong guesses come back slowly
            finally:
                gate.leave()
            return _login_page("That code is not right. Please try again.", 401)
        response = RedirectResponse("/", status_code=303)
        secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        response.set_cookie(auth.COOKIE_NAME, auth.token_for(access_code), max_age=auth.COOKIE_MAX_AGE,
                            httponly=True, samesite="lax", secure=secure)
        return response

    @app.get("/manifest.webmanifest")
    def manifest() -> FileResponse:
        return FileResponse(WEB_DIR / "manifest.webmanifest", media_type="application/manifest+json")

    @app.get("/sw.js")
    def service_worker() -> FileResponse:
        return FileResponse(WEB_DIR / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})

    @app.get("/capabilities")
    def capabilities() -> dict:
        return {"voice": voice is not None}

    async def _spoken(text: str, lang: str) -> str | None:
        if voice is None:
            return None
        try:
            return base64.b64encode(await voice.speak(text, lang)).decode("ascii")
        except VoiceError:
            return None  # the text reply still shows on screen

    @app.post("/ask", response_model=AskResponse)
    async def ask(request: Request, session_id: str, lang: str = "en", speak: bool = True) -> AskResponse:
        """Voice turn: the request body is the recorded audio, the reply has text and audio."""
        if voice is None:
            raise HTTPException(status_code=503, detail="Voice is not available")
        audio = await request.body()
        transcript = ""
        if audio:
            try:
                transcript = await voice.transcribe(audio, _audio_filename(request.headers.get("content-type")), lang)
            except VoiceError as exc:
                trouble = EXHAUSTED_MESSAGE if "(429)" in str(exc) else VOICE_TROUBLE
                return AskResponse(reply_text=trouble, known=False, kind="error")
        reply = await run_in_threadpool(assistant.handle, session_id, transcript, lang)
        return AskResponse(reply_text=reply.text, known=reply.known, kind=reply.kind, recipe=reply.recipe,
                           stage=reply.stage, step=reply.step, auto_next=reply.auto_next,
                           transcript=transcript, audio_b64=await _spoken(reply.text, lang) if speak else None)

    @app.post("/chat", response_model=ChatResponse)
    async def chat(request: ChatRequest) -> ChatResponse:
        reply = await run_in_threadpool(assistant.handle, request.session_id, request.text, request.lang)
        audio_b64 = await _spoken(reply.text, request.lang) if request.speak else None
        return ChatResponse(reply_text=reply.text, known=reply.known, kind=reply.kind,
                            recipe=reply.recipe, stage=reply.stage, step=reply.step,
                            auto_next=reply.auto_next, audio_b64=audio_b64)

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(WEB_DIR / "index.html")

    # Registered last, so it is the outermost layer and also marks the refused (401) answers.
    @app.middleware("http")
    async def add_launch_id(request: Request, call_next):
        response = await call_next(request)
        launch_id = os.environ.get("LAUNCH_ID")
        if launch_id:
            response.headers["X-Launch-Id"] = launch_id  # identifies this run; not a secret
        return response

    app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")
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
    return create_app(assistant, voice=McpVoice(), access_code=resolve_access_code())


def __getattr__(name: str):
    # `uvicorn cookbook.app:app` builds the real app lazily, so importing this module in tests is cheap.
    if name == "app":
        return build_default_app()
    raise AttributeError(name)
