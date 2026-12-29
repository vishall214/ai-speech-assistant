import base64
import json
import urllib.request
from websockets.sync.client import connect

url = "http://127.0.0.1:8000"
assert json.load(urllib.request.urlopen(url + "/health"))["mode"] == "demo"
request = urllib.request.Request(
    url + "/api/chat", b'{"message":"Hi"}', {"Content-Type": "application/json"}
)
assert urllib.request.urlopen(request).read() == b"Demo reply to Hi"
with connect("ws://127.0.0.1:8000/ws/voice", origin="http://localhost:5173") as ws:

    def event(kind, **data):
        ws.send(json.dumps(dict(type=kind, **data)))

    def expect(kind):
        msg = json.loads(ws.recv(timeout=3))
        assert msg["type"] == kind, msg["type"]
        return msg

    event("start_session")
    expect("session_ready")
    ws.send(bytes(640))
    text = expect("transcript_final")["text"]
    assert text in expect("assistant_text")["text"]
    assert base64.b64decode(expect("assistant_audio")["audio"])[:4] == b"RIFF"
    assert expect("assistant_audio")["caption"] == ""
    expect("assistant_done")
    event("text_message", text="Cancel me")
    old = expect("assistant_text")["turn_id"]
    event("interrupt")
    assert expect("interrupted")["turn_id"] == old
    event("text_message", text="Next")
    new = expect("assistant_text")["turn_id"]
    assert new > old and expect("assistant_audio")["turn_id"] == new
    assert expect("assistant_audio")["caption"] == ""
    expect("assistant_done")
    event("stop_session")
    assert list(ws) == []
print("Demo checks passed")
