# Relay for Windows

Use the included Start-Relay.cmd from the project root. It reuses .venv or creates one with py -3.11, installs core dependencies, verifies the local models and runs the prebuilt frontend and FastAPI on loopback. Python 3.11 x64 is recommended. The first run needs internet for Python packages and about 203 MiB of model files. Existing matching models are reused. A checksum mismatch stops setup without overwriting the file. Move that file aside, then retry.

## Settings

Keep your existing backend/.env. For a new folder, copy backend/.env.example to backend/.env and supply ANTHROPIC_API_KEY and a valid ANTHROPIC_MODEL for your account. Never put keys in frontend files. Process values have priority over backend/.env, followed by ai-layer/.env. Keep a single source for credentials. Old AI_MODE=demo settings no longer activate test responses. The launcher selects local recognition and synthesis. Only the offline test harness sets RELAY_OFFLINE_TEST=1.

Use WHISPER_MODEL=base or small. The downloader supplies the English en_US-lessac-medium voice. Keep PIPER_VOICE at that value unless you installed a compatible model and config. Multilingual recognition does not make that voice multilingual. For the default local-only speech setup leave GEMINI_FALLBACK_ENABLED=false. Claude receives the transcript and conversation history and can incur charges. If explicitly enabling Gemini, install ai-layer/requirements-gemini.txt in the same venv, set GEMINI_API_KEY and supported speech model IDs. This can send audio or reply text to Google on local inference failures. The Windows launcher requires healthy local models at startup even with fallback enabled.

## Use

Open http://127.0.0.1:5173/ and allow microphone access. Stay quiet for about two seconds. Speak a full question and pause. Speak during playback to interrupt. Select Low sensitivity if background speech triggers turns. Transcription runs at the end of a turn. If browser permission fails, allow the microphone on this origin and reload. Check http://127.0.0.1:8000/health for team mode and both readiness flags. Readiness verifies local models only. Authentication and billing are checked by the live provider when you send a message. Ctrl+C stops both servers. For repeat runs with installed dependencies use .venv\Scripts\python.exe run_relay.py.

## Development

The prebuilt frontend uses the same host on port 8000 and bundled defaults. To apply frontend/.env or source edits, run npm.cmd ci followed by npm.cmd run build in frontend with Node 24. The prebuild script generates local Silero assets. For development stop the launcher, run python -m uvicorn backend.main:app --port 8000 at the root in the venv and npm.cmd run dev in frontend. No separate AI server is needed.

## Verification

With both servers stopped, run from the root in the venv after installing models.

    python tests/local_routing.py
    python tests/local_turn.py
    python scripts/benchmark_local.py --model base --runs 3
    python tests/failures.py
    python -m pip install playwright
    python -m playwright install chromium
    python tests/browser_local.py
    python tests/browser.py

The first browser test uses the local models with mocked Claude. The second runs an explicit offline test server for interruption, UI and reconnect tests. For offline Gemini adapter tests install the optional SDK and run python backend/test_team.py and python ai-layer/test_stt.py. backend/measure.py prompts before making a billable live request. Server time excludes endpoint silence and speaker output. The UI latency is an estimate.
