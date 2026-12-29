"""Real adapters with offline network boundaries. No credentials required."""

import os, wave, base64, io
from unittest.mock import patch, AsyncMock
from types import SimpleNamespace as Obj

os.environ.update(
    AI_MODE="team",
    STT_PROVIDER="gemini",
    TTS_PROVIDER="gemini",
    GEMINI_API_KEY="offline",
    ANTHROPIC_API_KEY="offline",
    LIVE_STT="off",
    TTS_STREAM="1",
)
from main import app
from fastapi.testclient import TestClient
import llm, tts, stt
from pipeline import wav


def voice_fixture():
    return b"".join(
        int(8000 * ((i % 40) / 40 - 0.5)).to_bytes(2, "little", signed=True)
        for i in range(4800)
    )


class Stream:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    @property
    async def text_stream(self):
        yield "Hello "
        yield "Aswini!"
        yield " How are you?"


async def speech(**kwargs):
    async def packets():
        for _ in range(2):
            part = Obj(
                type="audio", data=base64.b64encode((b"\x00\x08" * 2400)).decode()
            )
            yield Obj(event_type="step.delta", delta=part)

    return packets()


with (
    patch.object(
        stt.client.aio.models,
        "generate_content",
        new=AsyncMock(return_value=Obj(text="Question")),
    ) as recognize,
    patch.object(llm.stream_client.messages, "stream", return_value=Stream()) as ask,
    patch.object(tts.client.aio.interactions, "create", side_effect=speech),
    TestClient(app) as client,
):
    assert (
        client.post("/api/chat", json={"message": "Hi"}).text
        == "Hello Aswini! How are you?"
    )
    with client.websocket_connect("/ws/voice") as ws:

        def event(kind):
            d = ws.receive_json()
            assert d["type"] == kind, d["type"]
            return d

        ws.send_json(dict(type="start_session", mime_type="audio/wav"))
        event("session_ready")
        for i in range(2):
            if i:
                ws.send_json(dict(type="audio_start", request_id=2))
                ws.send_bytes((b"\x00\x08" * 1200))
                ws.send_bytes((b"\x00\x08" * 1200))
                ws.send_json(dict(type="audio_end"))
            else:
                ws.send_bytes(wav((b"\x00\x08" * 2400), 16000))
            assert event("transcript_final")["text"] == "Question"
            assert recognize.call_args.kwargs["contents"][0].inline_data.data == wav(
                (b"\x00\x08" * 2400), 16000
            )
            for n in [1, 2]:
                text = event("assistant_text")
                assert text["segment"] == n
                for j in range(2):
                    d = event("assistant_audio")
                    assert d["caption"] == ("" if j else text["text"])
                    with wave.open(io.BytesIO(base64.b64decode(d["audio"]))) as f:
                        assert f.getparams()[:3] == (1, 2, 24000)
                        assert f.readframes(2400) == (b"\x00\x08" * 2400)
            assert "tts_first_ms" in event("assistant_done")["metrics"]
            assert len(ask.call_args.kwargs["messages"]) == 1 + i * 2
        ws.send_json(dict(type="stop_session"))
print("Team adapter checks passed with offline provider responses")
