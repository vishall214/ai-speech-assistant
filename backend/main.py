import asyncio
import json
import os
import sys
from pathlib import Path
from time import perf_counter
from typing import Literal
from dotenv import load_dotenv
from fastapi import Response, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

load_dotenv(Path(__file__).with_name(".env"))
backend_dir = Path(__file__).resolve().parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))
import pipeline as ai
import live
from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app):
    if ai.router:
        await ai.router.startup()
    try:
        yield
    finally:
        if ai.router:
            ai.router.close()


def providers():
    return ai.router.status() if ai.router else dict(stt="demo", tts="demo")


app = FastAPI(lifespan=lifespan)
origin = os.getenv("FRONTEND_ORIGIN") or "http://localhost:5173"
origins = [
    item.strip()
    for item in origin.split(",")
    if item.strip()
]
if origin == "http://localhost:5173":
    origins.append("http://127.0.0.1:5173")
if "http://localhost:5173" not in origins:
    origins.append("http://localhost:5173")
if "http://127.0.0.1:5173" not in origins:
    origins.append("http://127.0.0.1:5173")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
use_live = (
    ai.mode == "team"
    and ai.router
    and ai.router.stt == "gemini"
    and os.getenv("LIVE_STT") == "deepgram"
)
if use_live and not os.getenv("DEEPGRAM_API_KEY"):
    raise ValueError("LIVE_STT=deepgram requires DEEPGRAM_API_KEY")


class Entry(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class Chat(BaseModel):
    message: str = Field(min_length=1, max_length=4000, pattern=r"\S")
    history: list[Entry] = Field(default_factory=list, max_length=10)


@app.get("/")
@app.get("/health")
async def health():
    return dict(status="ok", mode=ai.mode, live_stt=use_live, providers=providers())


@app.get("/")
async def root():
    return dict(status="ok", service="Relay", mode=ai.mode)


@app.post("/api/chat", response_class=PlainTextResponse)
async def chat(body: Chat, response: Response):
    try:
        answer = await ai.chat(
            body.message.strip(), [item.model_dump() for item in body.history]
        )
        if ai.router and ai.usage.last.get():
            response.headers["X-Relay-Usage"] = json.dumps(ai.usage.last.get())
        return answer
    except Exception as exc:
        ai.failure("HTTP chat", exc)
        raise HTTPException(502, "AI service unavailable") from None


class Turn:
    def __init__(self, socket, number, msg, previous):
        self.ws, self.number = socket, number
        self.rid = msg.get("request_id")
        self.history = previous[:]
        if "history" in msg:
            items = TypeAdapter(list[Entry]).validate_python(msg["history"])
            self.history = [item.model_dump() for item in items[-10:]]
        self.tasks = []
        self.cancelled = False
        self.pcm = bytearray()
        self.queue = asyncio.Queue()
        self.recognizer = None
        self.streaming = False

    def spawn(self, coro):
        task = asyncio.create_task(coro)
        self.tasks.append(task)
        return task

    async def stop(self):
        self.cancelled = True
        for t in self.tasks:
            t.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    async def send(self, kind, **data):
        if not self.cancelled:
            await self.ws.send_json(
                dict(type=kind, turn_id=self.number, request_id=self.rid, **data)
            )

    async def partial(self, text):
        await self.send("transcript_partial", text=text)

    async def run(self, value, mime, previous):
        start = perf_counter()
        metrics = {}
        reply = []

        async def emit(kind, **data):
            if kind == "assistant_text":
                reply.append(data["text"])
            if kind == "assistant_done":
                previous[:] = [
                    *self.history,
                    dict(role="user", content=value[:4000]),
                    dict(role="assistant", content="".join(reply)[:4000]),
                ][-10:]
            await self.send(kind, **data)

        stage = "STT"
        try:
            async with asyncio.timeout(65):
                if isinstance(value, bytes):
                    text = ""
                    if self.recognizer:
                        try:
                            text = await asyncio.wait_for(self.recognizer, 4)
                        except Exception as exc:
                            ai.failure("live STT", exc)
                    value = text or await ai.recognize(value, mime)
                    metrics["stt_ms"] = ai.elapsed(start)
                    if not value.strip():
                        await self.send(
                            "error",
                            code="EMPTY_TRANSCRIPT",
                            message="No speech detected.",
                            recoverable=True,
                        )
                        return
                    await self.send(
                        "transcript_final",
                        text=value,
                        provider=(
                            "deepgram"
                            if text
                            else ai.router.last_stt.get()
                            if ai.router
                            else "demo"
                        ),
                    )
                stage = "Response"
                await ai.respond(value, self.history, emit, start, metrics)
        except Exception as exc:
            ai.failure(stage, exc)
            code = getattr(exc, "code", None)
            if stage == "STT" and not code:
                code = "STT_FAILED"
            elif stage == "Response" and not code:
                code = "LLM_FAILED"
            await self.send(
                "error",
                code=code,
                message=(
                    getattr(exc, "message", None)
                    if isinstance(getattr(exc, "message", None), str)
                    and getattr(exc, "code", None)
                    else stage + " failed. Please retry or type your question."
                ),
                retry_after_seconds=getattr(exc, "retry_after", None),
                recoverable=getattr(exc, "recoverable", True),
            )


@app.websocket("/ws/voice")
async def voice(ws: WebSocket):
    if ws.headers.get("origin") not in [None, *origins]:
        ai.log.warning(
            "Rejected WebSocket origin for /ws/voice"
        )
        return await ws.close(code=1008)
    await ws.accept()
    current = None
    previous = []
    mime = None
    number = 0

    async def begin(msg):
        nonlocal current, number
        if current:
            await current.stop()
        number += 1
        current = Turn(ws, number, msg, previous)

    try:
        while True:
            packet = await ws.receive()
            if packet["type"] == "websocket.disconnect":
                return
            frame = packet.get("bytes")
            try:
                if frame is not None:
                    if not mime or not 0 < len(frame) <= (
                        65536 if ai.mode == "demo" else 8 * 1024 * 1024
                    ):
                        raise ValueError()
                    if current and current.streaming:
                        if (
                            len(frame) % 2
                            or len(current.pcm) + len(frame) > 16000 * 2 * 61
                        ):
                            await current.stop()
                            current = None
                            raise ValueError()
                        current.pcm.extend(frame)
                        if current.recognizer:
                            current.queue.put_nowait(frame)
                    else:
                        await begin({})
                        current.spawn(current.run(frame, mime, previous))
                    continue
                msg = json.loads(packet["text"])
                if not isinstance(msg, dict):
                    raise ValueError()
                kind = msg.get("type")
                if kind == "stop_session":
                    break
                if kind == "start_session" and not mime:
                    if msg.get("mime_type", "audio/webm") not in (
                        "audio/webm",
                        "audio/wav",
                    ):
                        raise ValueError()
                    mime = msg.get("mime_type", "audio/webm")
                    await ws.send_json(
                        dict(
                            type="session_ready",
                            mode=ai.mode,
                            live_stt=use_live,
                            providers=providers(),
                        )
                    )
                elif not mime:
                    await ws.send_json(
                        dict(type="error", message="Send start_session first")
                    )
                elif kind == "interrupt":
                    if current:
                        await current.stop()
                        current = None
                    await ws.send_json(dict(type="interrupted", turn_id=number))
                elif kind == "text_message":
                    text = Chat.model_validate(
                        dict(message=msg.get("text"))
                    ).message.strip()
                    await begin(msg)
                    current.spawn(current.run(text, mime, previous))
                elif kind == "audio_start":
                    await begin(msg)
                    current.streaming = True
                    if use_live:
                        current.recognizer = current.spawn(
                            live.transcribe(current.queue, current.partial)
                        )
                elif kind == "audio_end" and current and current.streaming:
                    current.streaming = False
                    current.queue.put_nowait(None)
                    audio = ai.wav(bytes(current.pcm), 16000)
                    current.pcm.clear()
                    if not current.recognizer and not ai.validate_audio(audio, "audio/wav"):
                        await current.send(
                            "error",
                            code="INVALID_AUDIO",
                            message="No clear speech detected. Please try again.",
                            recoverable=True,
                        )
                        await current.stop()
                        current = None
                        continue
                    current.spawn(current.run(audio, "audio/wav", previous))
                else:
                    raise ValueError()
            except (ValueError, ValidationError):
                await ws.send_json(
                    dict(type="error", message="Invalid event, audio or message size")
                )
        await ws.close()
    except WebSocketDisconnect:
        pass
    finally:
        if current:
            await current.stop()
