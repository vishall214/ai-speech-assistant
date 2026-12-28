# Speech assistant backend

Copy these files into the repository's backend folder, preserving backend-task.md.
Aswini owns main.py, setup and React integration. Teammate owns pipeline.py,
AI imports and latency. Run smoke.py together before integrating.

## Local demo (Windows PowerShell, Python 3.11+)
From backend run

    py -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000

With an active virtual environment use uvicorn main:app --reload --port 8000.
In a second terminal in backend run .\.venv\Scripts\python.exe smoke.py
with default settings. Each two binary frames give a fixed transcript.
The demo echoes text and produces a short tone. No keys required.
GET /health returns status and mode. POST /api/chat accepts JSON
{"message":"Hi"} and returns plain text. Test at http://127.0.0.1:8000/docs.

## Proposed contract for team review
Default browser origin is http://localhost:5173. Override FRONTEND_ORIGIN
in backend/.env for another origin. Connect to ws://127.0.0.1:8000/ws/voice.
Send {"type":"start_session"} and wait for session_ready with mode.
Send binary signed PCM16 little endian mono 16 kHz, 640 bytes per 20 ms.
Use resampled PCM, not a MediaRecorder WebM blob. Alternatively send
{"type":"text_message","text":"Hi"} for spoken replies.
All server messages are JSON with type. Replace transcript_partial text,
commit transcript_final text. Append assistant_text text deltas.
Queue assistant_audio audio (base64, mime_type audio/wav) as independent
WAV clips in arrival order. assistant_done ends generation.
Response events carry increasing turn_id per connection. On interrupt,
stop playback immediately, clear queued clips, send {"type":"interrupt"}
and ignore response events through the interrupted acknowledgement.
Discard old turn IDs including delayed playback callbacks. Clear old
playback on a newer turn. Errors use type error with message.
Send {"type":"stop_session"} to close.

## Real integration pending
Confirm formats, names and end-of-speech semantics with both teams.
Install AI dependencies and copy .env.example to .env. Set AI_MODE=team
and configure provider keys on the server only. Restart. Adjust pipeline.py
to match sibling ai-layer modules when available. Proposed interfaces

- stt.transcribe(async byte iterator) yields (text, is_final) asynchronously
  for the session. Final means end of utterance.
- llm.generate_response(text) returns awaited string or async text deltas.
- tts.generate_speech(sentence) returns awaited WAV bytes or an async
  stream of independently playable WAV clips. Adapt raw fragments first.

Use nonblocking functions. Test a real mic, transcript accuracy, audible
reply, interruption during playback, next turn and typed fallback together.
Record first_audio_ms from Uvicorn for several real turns, comparing each
to 1500 ms. Timing starts on STT final and ends after first audio send.
It excludes browser playback and any delay before STT final. Demo timing
includes a deliberate 100 ms test delay and cannot establish real latency.
