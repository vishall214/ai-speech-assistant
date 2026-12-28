"""Run with python test_team.py in a fresh process. No external requests."""
import os
import io
import wave
import base64
import time
from types import SimpleNamespace as Obj
from unittest.mock import patch
from fastapi.testclient import TestClient

os.environ.update(AI_MODE="team", GEMINI_API_KEY="offline", ANTHROPIC_API_KEY="offline")
from main import app
import stt, llm, tts

pcm = bytes(4800)
part = Obj(inline_data=Obj(data=pcm))
speech = Obj(candidates=[Obj(content=Obj(parts=[part]))])
answer = Obj(content=[Obj(type="text", text="Hello!")])


def render(**kwargs):
    if kwargs["contents"] == "Hello!":
        time.sleep(0.15)
    return speech


with patch.object(stt.client.models, "generate_content", return_value=Obj(text="Question")) as recognize, \
     patch.object(llm.client.messages, "create", return_value=answer) as ask, \
     patch.object(tts.client.models, "generate_content", side_effect=render), TestClient(app) as client:
    assert client.post("/api/chat", json={"message":"Hi"}).text == "Hello!"
    with client.websocket_connect("/ws/voice") as ws:
        ws.send_json({"type":"start_session","mime_type":"audio/wav"})
        assert ws.receive_json()["type"] == "session_ready"
        buf = io.BytesIO()
        with wave.open(buf, "wb") as f:
            f.setparams((1,2,16000,0,"NONE",""))
            f.writeframes(pcm)
        ws.send_bytes(buf.getvalue())
        assert ws.receive_json()["text"] == "Question"
        assert recognize.call_args.kwargs["contents"][0].inline_data.data == buf.getvalue()
        assert ws.receive_json()["text"] == "Hello!"
        assert ask.call_args.kwargs["messages"][0]["content"] == "Question"
        data = ws.receive_json()
        with wave.open(io.BytesIO(base64.b64decode(data["audio"]))) as f:
            assert f.getparams()[:3] == (1,2,24000)
            assert f.readframes(2400) == pcm
        assert ws.receive_json()["type"] == "assistant_done"
        ws.send_json({"type":"text_message","text":"stop me"})
        old = ws.receive_json()["turn_id"]
        ws.send_json({"type":"interrupt"})
        assert ws.receive_json()["type"] == "interrupted"
        ws.send_json({"type":"text_message","text":"next"})
        new = ws.receive_json()["turn_id"]
        assert new > old and ws.receive_json()["turn_id"] == new
        assert ws.receive_json()["type"] == "assistant_done"
        ws.send_json({"type":"stop_session"})
print("Team adapter checks passed with offline provider responses")
