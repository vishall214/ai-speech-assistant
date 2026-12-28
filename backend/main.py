import asyncio
import json
import os
from time import perf_counter
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

load_dotenv()
import pipeline

app = FastAPI()
origins = [os.getenv("FRONTEND_ORIGIN") or "http://localhost:5173"]
app.add_middleware(CORSMiddleware, allow_origins=origins,
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type"])


class Chat(BaseModel):
    message: str = Field(min_length=1, max_length=4000, pattern=r"\S")


@app.get("/health")
async def health():
    return {"status": "ok", "mode": pipeline.mode}


@app.post("/api/chat", response_class=PlainTextResponse)
async def chat(body: Chat):
    try:
        return await pipeline.chat(body.message.strip())
    except Exception:
        raise HTTPException(502, "AI service unavailable") from None


@app.websocket("/ws/voice")
async def voice(ws: WebSocket):
    if ws.headers.get("origin") not in [None, *origins]:
        return await ws.close(code=1008)
    await ws.accept()
    audio = asyncio.Queue(maxsize=100)
    lock = asyncio.Lock()
    ready = False
    mime = "audio/webm"
    listener = reply = None
    packet = {"type": "websocket.disconnect"}
    turn = 0

    async def send(kind, token=None, **data):
        async with lock:
            if token is not None:
                if token != turn:
                    raise asyncio.CancelledError
                data["turn_id"] = token
            await ws.send_json({"type": kind, **data})

    def cancel():
        nonlocal turn
        turn += 1
        if reply and not reply.done():
            reply.cancel()

    async def answer(text, token, ended):
        async def emit(kind, **data):
            await send(kind, token, **data)
        try:
            if isinstance(text, bytes):
                text = await asyncio.to_thread(pipeline.transcribe_audio, text, mime)
                if not text.strip():
                    raise ValueError("Empty transcript")
                await emit("transcript_final", text=text)
            await pipeline.respond(text, emit, ended)
        except Exception:
            await emit("error", message="Response generation failed")

    def start(text, ended=None):
        nonlocal reply
        cancel()
        reply = asyncio.create_task(answer(text, turn, ended))

    async def frames():
        while True:
            yield await audio.get()

    async def listen():
        try:
            async for text, final in pipeline.transcribe(frames()):
                ended = perf_counter()
                if not text.strip():
                    continue
                if final:
                    previous = turn
                    await send("transcript_final", text=text)
                    if previous == turn:
                        start(text, ended)
                else:
                    await send("transcript_partial", text=text)
        except Exception:
            await send("error", message="Speech recognition failed. Reconnect.")

    try:
        while True:
            packet = await ws.receive()
            if packet["type"] == "websocket.disconnect":
                break
            frame = packet.get("bytes")
            if frame is not None:
                if ready and pipeline.mode == "team" and 0 < len(frame) <= 8 * 1024 * 1024:
                    start(frame, perf_counter())
                elif listener and not listener.done() and 0 < len(frame) <= 65536 and not audio.full():
                    audio.put_nowait(frame)
                else:
                    await send("error", message="Audio rejected. Check session and frame size.")
                continue
            try:
                msg = json.loads(packet["text"])
            except ValueError:
                msg = {}
            kind = msg.get("type") if isinstance(msg, dict) else None
            if kind == "stop_session":
                break
            if kind == "start_session" and not ready:
                mime = msg.get("mime_type", "audio/webm")
                if mime not in ("audio/webm", "audio/wav"):
                    await send("error", message="Choose audio/webm or audio/wav")
                    continue
                ready = True
                if pipeline.mode == "demo":
                    listener = asyncio.create_task(listen())
                await send("session_ready", mode=pipeline.mode)
            elif not ready:
                await send("error", message="Send start_session first")
            elif kind == "interrupt":
                old = turn
                cancel()
                await send("interrupted", turn_id=old)
            elif kind == "text_message" and isinstance(msg.get("text"), str) and 0 < len(msg["text"].strip()) <= 4000:
                start(msg["text"].strip())
            else:
                await send("error", message="Invalid event or text")
    except WebSocketDisconnect:
        pass
    finally:
        cancel()
        if listener:
            listener.cancel()
        await asyncio.gather(*(t for t in (listener, reply) if t), return_exceptions=True)
        if packet["type"] != "websocket.disconnect":
            await ws.close()
