"""Offline provider, timing, interruption and input regression checks."""

import asyncio, sys, os
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
os.environ.update(AI_MODE="demo", FRONTEND_ORIGIN="http://localhost:5173")
import main, pipeline, live


async def broken(text):
    raise TimeoutError()
    yield b""


async def tokens(text, history):
    yield "First sentence."
    await asyncio.sleep(0.25)
    yield " Last sentence."


async def synthetic(text):
    yield bytes(100)


async def failed_stt(audio, mime):
    raise ValueError()


async def partial(queue, send):
    await queue.get()
    await send("Testing")
    await queue.get()
    return "Testing audio"


with TestClient(main.app) as client:
    for text in ("", "    ", "a" * 4001):
        assert client.post("/api/chat", json={"message": text}).status_code == 422
    with client.websocket_connect(
        "/ws/voice", headers={"origin": "http://127.0.0.1:5173"}
    ) as ws:

        def send(kind, **rest):
            ws.send_json(dict(type=kind, **rest))

        def expect(kind):
            packet = ws.receive_json()
            assert packet["type"] == kind, packet["type"]
            return packet

        send("text_message", text="bad")
        expect("error")
        send("start_session")
        expect("session_ready")
        with patch.object(pipeline, "stream_speech", broken):
            send("text_message", text="test", request_id=1)
            assert expect("assistant_text")["text"] == expect("text_only")["text"]
            expect("assistant_done")
        with patch.object(pipeline, "recognize", failed_stt):
            ws.send_bytes(bytes(42))
            expect("error")
        with (
            patch.object(pipeline, "stream_response", tokens),
            patch.object(pipeline, "stream_speech", synthetic),
        ):
            send("text_message", text="one", request_id=2)
            assert expect("assistant_text")["text"] == "First sentence."
            assert "llm_ms" not in expect("assistant_audio")["metrics"]
            send("interrupt")
            expect("interrupted")
            with (
                patch.object(main, "use_live", True),
                patch.object(live, "transcribe", partial),
            ):
                send("audio_start", request_id=3)
                ws.send_bytes(bytes(100))
                assert expect("transcript_partial")["text"] == "Testing"
                send("audio_end")
                assert expect("transcript_final")["text"] == "Testing audio"
                for _ in range(2):
                    assert expect("assistant_text")["request_id"] == 3
                    assert expect("assistant_audio")["request_id"] == 3
                expect("assistant_done")
        send("stop_session")
print(
    "Validation, fallback, streaming overlap, cancellation and partial transcript tests passed"
)
