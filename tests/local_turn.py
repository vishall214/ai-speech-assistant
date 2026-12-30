"""Real recognition and speech synthesis, mock Claude only. No live API calls."""

import sys, os, io, wave, base64
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
os.environ.update(
    AI_MODE="team",
    ANTHROPIC_API_KEY="offline",
    STT_PROVIDER="faster_whisper",
    TTS_PROVIDER="piper",
    GEMINI_FALLBACK_ENABLED="false",

)
from main import app
from fastapi.testclient import TestClient
import llm


class Reply:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    @property
    async def text_stream(self):
        yield "A microphone converts sound "
        yield "into an electrical signal."

    async def get_final_message(self):
        return SimpleNamespace(usage=SimpleNamespace(input_tokens=42, output_tokens=12))


if "--serve" in sys.argv:
    import uvicorn
    with patch.object(llm.stream_client.messages, "stream", return_value=Reply()):
        uvicorn.run(app, host="127.0.0.1", port=8000)
    sys.exit(0)

with (
    patch.object(llm.stream_client.messages, "stream", return_value=Reply()),
    TestClient(app) as client,
):
    status = client.get("/health").json()["providers"]
    print(status)
    assert status["whisper_ready"] and status["piper_ready"]
    with client.websocket_connect("/ws/voice") as ws:
        ws.send_json(dict(type="start_session", mime_type="audio/wav"))
        assert ws.receive_json()["type"] == "session_ready"
        ws.send_json(dict(type="audio_start", request_id=7))
        with wave.open(str(root / "frontend/public/test-speech.wav")) as wav:
            while block := wav.readframes(512):
                ws.send_bytes(block)
        ws.send_json(dict(type="audio_end"))
        seen = set()
        while True:
            d = ws.receive_json()
            kind = d["type"]
            assert kind != "error", d
            seen.add(kind)
            if kind == "transcript_final":
                print("Whisper:", d["text"])
                assert (
                    "microphone" in d["text"].lower()
                    and d["provider"] == "faster_whisper"
                )
            if kind == "assistant_audio":
                with wave.open(io.BytesIO(base64.b64decode(d["audio"]))) as f:
                    print("Piper output Hz", f.getframerate())
                    assert f.getframerate() == 22050 and f.getnframes() > 100
                assert d["provider"] == "piper"
            if kind == "assistant_done":
                assert d["usage"]["input"] == 42 and d["usage"]["output"] == 12
                print("Offline timings (mock LLM)", d["metrics"])
                break
        assert {"transcript_final", "assistant_text", "assistant_audio"} <= seen
        ws.send_json(dict(type="stop_session"))
assert "google.genai" not in sys.modules
print("Local turn passed")
