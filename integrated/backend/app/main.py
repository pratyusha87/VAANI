import asyncio
import logging
import time
from collections import Counter
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.websockets import WebSocketState

from .audit import AuditLog
from .banking import Capability, DebitAction, MissingBankingInputs
from .config import Settings
from .conversation import ConversationEngine
from .dialogue import Dialogue
from .official import OfficialBank
from .insights import EVENTS, LOCAL_SPEECH_EVIDENCE, latency_evidence
from .local_speech import CUE_DIR, CUE_TEXT, MAX_BYTES, LocalRecognizer
from .local_synthesis import LocalSynthesis


@asynccontextmanager
async def lifespan(application: FastAPI):
    application.state.dialogue = Dialogue(application.state.engine)
    # Pay the default local recognizer's import and VAD setup cost before the
    # first caller speaks. No microphone, user session or banking input.
    started = time.perf_counter()
    logger = logging.getLogger("uvicorn.error")
    try:
        await run_in_threadpool(application.state.local_recognizer.transcribe, bytes(32000), "en")
        logger.info("Local English recognizer prepared in %.1f ms", (time.perf_counter() - started) * 1000)
    except HTTPException:
        logger.warning("Local English speech warmup unavailable. Text banking is available.")
    application.state.screen_cues = {}
    for language, instruction in CUE_TEXT.items():
        started = time.perf_counter()
        try:
            cue, _, _ = await run_in_threadpool(application.state.local_synthesis.speak, instruction, language)
            application.state.screen_cues[language] = cue
            logger.info("Local %s voice prepared in %.1f ms", language, (time.perf_counter() - started) * 1000)
        except HTTPException:
            logger.warning("Local %s voice warmup unavailable. Text banking is available.", language)
    yield


app = FastAPI(title="Vaani", lifespan=lifespan)
settings = Settings.from_environment()
official_db = Path.home() / "AppData" / "Local" / "Vaani" / "official.sqlite3"
app.state.engine = ConversationEngine(
    OfficialBank(official_db) if official_db.is_file() else MissingBankingInputs(),
    settings.approval_secret, AuditLog(Path(".vaani/audit.sqlite3")),
)
app.state.voice_provider = None
app.state.local_recognizer = LocalRecognizer()
app.state.local_synthesis = LocalSynthesis()
app.state.dialogue = Dialogue(app.state.engine)

Language = Literal["en", "hi", "hinglish"]
Token = Annotated[str, Header(alias="X-Vaani-Call", max_length=80)]


class StartCall(BaseModel, extra="forbid"):
    language: Language


class Message(BaseModel, extra="forbid"):
    text: str = Field(min_length=1, max_length=500)
    speak: bool = False
    local_revision: int | None = Field(default=None, ge=0)


class Approval(BaseModel):
    challenge: str = Field(min_length=10, max_length=80)
    secret: str = Field(min_length=1, max_length=256)
    profile: str | None = Field(default=None, pattern=r"^P[0-9]{3,6}$")


class VoiceStart(BaseModel):
    token: str = Field(min_length=10, max_length=80)
    sample_rate: Literal[16000, 24000, 32000, 44100, 48000]


class DebitPreview(BaseModel, extra="forbid"):
    card_reference: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    action: DebitAction


class DebitConfirmation(BaseModel, extra="forbid"):
    confirmation_id: str = Field(min_length=10, max_length=80)
    speak: bool = False


class OperatorRequest(BaseModel):
    secret: str = Field(min_length=1, max_length=256)


class AgentUpdate(OperatorRequest):
    text: str = Field(min_length=1, max_length=500)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError):
    return JSONResponse({"detail": "The request fields are invalid."}, status_code=422)


@app.middleware("http")
async def restrict_browser_origins(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin is not None and origin not in settings.origins:
        return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/calls")
def start_call(body: StartCall):
    token, call = app.state.engine.start(body.language)
    return {"token": token, "interaction": call.interaction,
            "voice_available": app.state.voice_provider is not None}


@app.delete("/api/calls/current")
def end_call(token: Token):
    app.state.engine.end(token)
    return {"ended": True}


@app.get("/api/calls/current")
def call_status(token: Token):
    engine = app.state.engine
    with engine.lock:
        call = engine.get(token)
        now = time.monotonic()
        return {
            "authenticated": call.authenticated_until > now,
            "approval_ms": max(0, int((call.authenticated_until - now) * 1000)),
            "challenge_active": bool(call.challenge and call.challenge_expires > now),
            "handoff_requested": call.handoff,
            "handoff_accepted": call.handoff_accepted,
            "agent_updates": list(call.agent_updates),
            "audit": list(call.audit),
            "event_counts": dict(Counter(event["event"] for event in call.audit)),
        }


@app.put("/api/calls/language")
def change_language(body: StartCall, token: Token):
    engine = app.state.engine
    with engine.lock:
        call = engine.get(token)
        call.interrupt()
        call.clear_context()
        call.language = body.language
        engine.record(call, "call.language_changed")
        return {"language": call.language}


@app.post("/api/calls/text")
def send_text(body: Message, token: Token):
    engine = app.state.engine
    with engine.lock:
        call = engine.get(token)
        call.interrupt()
        call.clear_context()
        return {"answer": engine.answer(call, body.text)}


@app.post("/api/calls/turn")
async def conversation_turn(body: Message, token: Token, request: Request):
    if body.speak:
        require_loopback(request)
    dialogue = app.state.dialogue
    if dialogue.engine is not app.state.engine:
        dialogue = Dialogue(app.state.engine)
    try:
        return await dialogue.turn(token, body.text, speak=body.speak, expected_revision=body.local_revision)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Conversation provider unavailable") from None


def require_loopback(request: Request) -> None:
    if not request.client or request.client.host not in {"127.0.0.1", "::1"}:
        raise HTTPException(403, "On-device speech requires a loopback connection")


@app.post("/api/calls/local-transcribe")
async def local_transcribe(request: Request, token: Token, response: Response):
    require_loopback(request)
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "Expected 16 kHz mono PCM audio")
    engine = app.state.engine
    with engine.lock:
        call = engine.get(token)
        # Also invalidate at ingestion for clients that did not signal speech onset.
        call.interrupt()
        revision = call.turn_revision
        language = call.language
    pcm = bytearray()
    async for chunk in request.stream():
        if len(pcm) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Audio is too long")
        pcm.extend(chunk)
    transcript, elapsed = await run_in_threadpool(app.state.local_recognizer.transcribe, bytes(pcm), language)
    with engine.lock:
        current = engine.get(token)
        if current.turn_revision != revision:
            raise HTTPException(409, "A newer turn replaced this request")
        if not transcript.strip():
            current.clear_context()
    response.headers["X-Local-Turn-Revision"] = str(revision)
    return {"transcript": transcript, "stt_ms": round(elapsed, 1)}


@app.get("/api/calls/local-audio/{speech_id}")
async def local_audio(speech_id: str, request: Request, token: Token):
    require_loopback(request)
    engine = app.state.engine
    with engine.lock:
        call = engine.get(token)
        speech = engine.get_speech(call, speech_id)
        language = speech.language
    started = time.perf_counter()
    wav, first_ms, synth_ms = await run_in_threadpool(app.state.local_synthesis.speak, speech.text, language)
    with engine.lock:
        engine.get_speech(engine.get(token), speech_id)
    return Response(wav, media_type="audio/wav", headers={
        "X-Local-First-Audio-Ms": f"{first_ms:.1f}",
        "X-Local-Synthesis-Ms": f"{synth_ms:.1f}",
        "X-Local-Audio-Server-Ms": f"{(time.perf_counter() - started) * 1000:.1f}",
    })


@app.get("/api/speech/screen-cue/{language}")
def screen_cue(language: Language):
    # File names and cue wording are fixed. No user or bank data is synthesised.
    voice = "en" if language == "en" else "hi"
    if cue := getattr(app.state, "screen_cues", {}).get(voice):
        return Response(cue, media_type="audio/wav")
    path = CUE_DIR / f"{voice}.wav"
    if not path.is_file():
        raise HTTPException(404, "Cached cue is unavailable")
    return FileResponse(path, media_type="audio/wav")


@app.get("/api/calls/banking/{capability}")
def read_banking(capability: Capability, token: Token):
    engine = app.state.engine
    with engine.lock:
        return {"answer": engine.read(engine.get(token), capability)}


@app.post("/api/calls/debit/prepare")
def prepare_debit(body: DebitPreview, token: Token):
    engine = app.state.engine
    with engine.lock:
        call = engine.get(token)
        call.interrupt()
        call.clear_context()
        return engine.prepare_debit(call, body.card_reference, body.action)


@app.post("/api/calls/debit/confirm")
def confirm_debit(body: DebitConfirmation, token: Token, request: Request):
    if body.speak:
        require_loopback(request)
    engine = app.state.engine
    with engine.lock:
        call = engine.get(token)
        result = {"outcome": engine.confirm_debit(call, body.confirmation_id)}
        call.speech = None
        if body.speak and (speech := engine.debit_narration(call, verified=True)):
            result.update(speech_id=speech.id, spoken_caption=speech.text)
        return result


@app.delete("/api/calls/debit/preview")
def cancel_debit_preview(token: Token, reset_context: bool = False):
    engine = app.state.engine
    with engine.lock:
        call = engine.get(token)
        call.interrupt()
        if reset_context:
            call.clear_context()
        return {"cancelled": True}


@app.post("/api/calls/challenge")
def challenge(token: Token):
    engine = app.state.engine
    with engine.lock:
        return {"challenge": engine.begin_approval(engine.get(token))}


@app.post("/api/approval")
def approve(body: Approval):
    app.state.engine.approve(body.challenge, body.secret, body.profile)
    return {"approved": True}


@app.post("/api/calls/handoff")
def handoff(token: Token):
    engine = app.state.engine
    with engine.lock:
        engine.request_handoff(engine.get(token))
    return {"status": "requested"}


@app.post("/api/insights")
def insights(body: OperatorRequest):
    engine = app.state.engine
    engine.require_operator(body.secret)
    return {
        "audit_available": engine.audit_log is not None,
        "events": engine.audit_log.summary(EVENTS) if engine.audit_log else {},
        "synthetic_latency": latency_evidence(),
        "offline_speech": LOCAL_SPEECH_EVIDENCE,
    }


@app.post("/api/agent/queue")
def agent_queue(body: OperatorRequest):
    return {"requests": app.state.engine.handover_queue(body.secret)}


@app.post("/api/agent/queue/{interaction}/accept")
def agent_accept(interaction: str, body: OperatorRequest):
    app.state.engine.accept_handover(interaction, body.secret)
    return {"status": "accepted"}


@app.post("/api/agent/queue/{interaction}/update")
def agent_update(interaction: str, body: AgentUpdate):
    app.state.engine.send_agent_update(interaction, body.secret, body.text)
    return {"status": "delivered_locally"}


@app.websocket("/api/voice")
async def voice(socket: WebSocket):
    if socket.headers.get("origin") not in settings.origins:
        await socket.close(code=1008)
        return
    await socket.accept()
    attached = None
    try:
        start = VoiceStart.model_validate(await asyncio.wait_for(socket.receive_json(), 5))
        engine = app.state.engine
        with engine.lock:
            call = engine.get(start.token)
            if call.voice_connected:
                raise HTTPException(409, "Voice is already connected for this session")
            call.voice_connected = True
            attached = call
        provider = app.state.voice_provider
        if provider is None:
            await socket.send_json({"type": "status", "text": "Live speech providers are unavailable."})
            await socket.close(code=1013)
            return

        connection = (
            provider.open_call(start.token, call.language, start.sample_rate)
            if hasattr(provider, "open_call") else provider.open(call.language, start.sample_rate)
        )
        async with connection as stream:
            async def send_events():
                async for event in stream.events():
                    engine.get(start.token)
                    await socket.send_json(event.model_dump(exclude_none=True))

            async def receive_frames():
                while True:
                    frame = await asyncio.wait_for(socket.receive(), 15)
                    if frame["type"] == "websocket.disconnect":
                        return
                    engine.get(start.token)
                    data = frame.get("bytes")
                    if data and len(data) % 2 == 0 and len(data) <= 4096:
                        await stream.send_pcm16(data)
                    elif frame.get("text") == "interrupt":
                        await stream.interrupt()
                    else:
                        raise ValueError("Invalid voice frame")

            tasks = [asyncio.create_task(send_events()), asyncio.create_task(receive_frames())]
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
            finally:
                for task in tasks:
                    if not task.done():
                        task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
        if socket.client_state == WebSocketState.CONNECTED:
            await socket.close()
    except WebSocketDisconnect:
        return
    except (ValueError, ValidationError, HTTPException, TimeoutError):
        with suppress(RuntimeError, WebSocketDisconnect):
            await socket.close(code=1008)
    except Exception:
        with suppress(RuntimeError, WebSocketDisconnect):
            await socket.close(code=1011)
    finally:
        if attached is not None:
            with engine.lock:
                attached.voice_connected = False
