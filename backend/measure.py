"""Optional one-turn team benchmark. Sends a WAV to a running local team backend."""

import json, sys, time, wave
from pathlib import Path
from websockets.sync.client import connect

sample = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else Path(__file__).resolve().parents[1] / "frontend" / "public" / "test-speech.wav"
)
with wave.open(str(sample)) as file:
    if file.getparams()[:3] != (1, 2, 16000):
        raise SystemExit("Use a 16 kHz mono PCM16 WAV.")
    if file.getnframes() > 16000 * 59:
        raise SystemExit("Use less than 59 seconds of audio.")
    pcm = file.readframes(file.getnframes())
with connect("ws://127.0.0.1:8000/ws/voice", max_size=16 * 1024 * 1024) as ws:

    context={}
    def send(event):
        ws.send(json.dumps(dict(type=event,context=context)))

    send("start_session")
    hello = json.loads(ws.recv(timeout=10))
    if hello.get("mode") != "team":
        raise SystemExit(
            "Set AI_MODE=team and restart first. Demo timings do not represent AI."
        )
    if "--confirm" not in sys.argv[2:]:
        print(
            "This sends",
            sample.name,
            "to the configured AI providers. Charges may apply.",
        )
        if input("Continue? Type yes: ").lower() != "yes":
            raise SystemExit("Cancelled")
    if hello.get("workspace"):
        import secrets, httpx
        token=secrets.token_hex(32)
        client=httpx.Client(base_url="http://127.0.0.1:8000",headers={"X-Workspace":token})
        context=dict(workspace=token,chat=client.post("/api/chats").raise_for_status().json()["_id"])
        import atexit
        atexit.register(client.delete,"/api/chats/"+context["chat"])
    send("audio_start")
    for i in range(0, len(pcm), 640):
        ws.send(pcm[i : i + 640])
        time.sleep(0.020)
    start = time.perf_counter()
    send("audio_end")
    first = None
    while True:
        p = json.loads(ws.recv(timeout=75))
        if p["type"] == "assistant_audio" and first is None:
            first = round(1000 * (time.perf_counter() - start))
        if p["type"] == "error":
            raise SystemExit(p["message"])
        if p["type"] == "assistant_done":
            print("Server measurements", p["metrics"])
            if first is None:
                raise SystemExit("No audio. Check TTS provider and server log.")
            print("End event to first audio RECEIVED (ms)", first)
            print(
                "Use the browser panel for the estimated latency including silence and playback."
            )
            break
    send("stop_session")
