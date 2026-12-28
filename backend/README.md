# Speech assistant backend

Merge this backend folder into the cloned repository alongside ai-layer and frontend.
Keep the AI team's existing files. Python 3.11+ required.

## Windows PowerShell from backend

    py -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt -r ..\ai-layer\requirements.txt
    .\.venv\Scripts\python.exe test_team.py
    .\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000

With a virtual environment active use uvicorn main:app --reload --port 8000.
The offline team test uses the actual AI modules with mocked provider responses.
If using a SOCKS proxy, install socksio as well.
Default demo mode uses no keys. In another backend terminal run
.\.venv\Scripts\python.exe smoke.py against demo mode.
Two binary frames up to 64 KiB each simulate a turn with a fixed partial and
final transcript, echo reply and tone. Do not use demo for latency claims.

## Team mode

Copy .env.example to backend/.env if absent. Set AI_MODE=team and put
GEMINI_API_KEY and ANTHROPIC_API_KEY in backend/.env or ai-layer/.env.
Omit empty key lines in backend/.env if using ai-layer/.env.
Keep credentials out of React and Git. Restart after configuration changes.
GET http://127.0.0.1:8000/health reports the mode. It does not check credentials.
At /docs test POST /api/chat with {"message":"Hello"} for a plain text answer.
Actual provider calls may incur charges.

## Proposed React contract for team mode

Use origin http://localhost:5173 or set FRONTEND_ORIGIN to the exact React origin.
Connect to ws://127.0.0.1:8000/ws/voice and send
{"type":"start_session","mime_type":"audio/webm"} or choose audio/wav.
Wait for session_ready with mode team. For each utterance collect MediaRecorder
chunks until onstop and send the combined WebM Blob in ONE binary message
(max 8 MiB). Use a new recording per turn. Raw PCM frames are unsupported.
Alternatively send {"type":"text_message","text":"Hello"} for a spoken reply.

JSON type order for voice is transcript_final (text), assistant_text (text),
assistant_audio (audio as base64, mime_type audio/wav), assistant_done.
Output is mono 24 kHz 16-bit WAV. Queue audio clips in arrival order.
Typed messages skip the transcript. Show error.message on error events.
On interruption clear playback and queued clips immediately, send
{"type":"interrupt"} and ignore responses until interrupted. Reject stale
turn_id values, including delayed playback callbacks. A new turn supersedes
the previous one. Provider threads may finish after cancellation but stale
output is discarded. Send {"type":"stop_session"} to close.

Team STT provides a single final transcript. Streaming partial transcripts
require a new AI interface. The first_audio_ms log runs from recording receipt
to first audio send, including STT. Receipt approximates end of speech and
excludes browser recording finalization, upload and playback. Compare real
measurements with 1500 ms. Verify real keys, model access, mic, playback,
interrupt and next turn in React before sign-off.
