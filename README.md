# Relay | Real-time speech assistant

A revision of ai-speech-assistant-main (2).zip. The React, FastAPI and AI folders stay separate. The existing task documents are the original briefs. Use this guide for the updated implementation.

## Install safely on Windows

Use a new folder to try this version. Keep the previous working tree as a backup. The ZIP is complete. The separate Git patch is an alternative for the exact original revision. Do not use both methods. Before using the patch, commit or back up your changes, then run these in the repository root (adjust the download path).

~~~powershell
git status --short
git apply --check "$HOME\Downloads\relay-changes.patch"
# Only if the check succeeds
git apply "$HOME\Downloads\relay-changes.patch"
~~~

Stop on a conflict. No forced resets or deletion of local changes are needed. The patch contains a binary synthetic test WAV, so download it intact. To reverse an otherwise unmodified patch, check with git apply --reverse --check before using git apply --reverse. No secrets are included.

### Terminal 1 • PowerShell in the extracted project root

Use Python 3.11 or 3.12 and Node 22.12+ or 24. Tested on Python 3.12 and Node 24. Use a fresh environment for side-by-side testing.

~~~powershell
if (!(Test-Path .\.venv\Scripts\python.exe)) { py -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r ai-layer\requirements.txt
if (!(Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
.\.venv\Scripts\python.exe backend\test_team.py
.\.venv\Scripts\python.exe tests\failures.py
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn main:app --port 8000
~~~

If your proxy requires SOCKS, install socksio in that same environment. The failures test deliberately produces two warning messages. The final line should say the checks passed.

### Terminal 2 • PowerShell in the extracted project root

~~~powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev
~~~

Open http://localhost:5173 in Chrome or Edge. Use the served URL, never double-click index.html. On the first run use demo mode. Ask a question, watch the loading lines and listen for the two-note tone. Click Start voice once and grant permission. Speak, pause, and speak again over playback. Pause mic releases the microphone and sends any active utterance. The square button stops the response. Type if microphone access is unavailable.

### Enable real speech

1. Replace any previously exposed credentials with new keys. Revoke old ones. Never enter them in frontend files, screenshots, chat, or Git.
2. In backend/.env set AI_MODE=team, ANTHROPIC_API_KEY and GEMINI_API_KEY. Compare model names with backend/.env.example. Keep any account-specific working models. Existing nonempty environment values take priority, then backend/.env, then ai-layer/.env. Clear duplicate stale entries. Leave LIVE_STT=off initially.
3. Restart Terminal 1's server after changing configuration. http://127.0.0.1:8000/health should return mode team. Health checks configuration only. Swagger is at http://127.0.0.1:8000/docs. A real question can incur API costs.
4. Gemini transcribes completed utterances. For optional interim captions, set LIVE_STT=deepgram and DEEPGRAM_API_KEY in backend/.env. Set STT_LANGUAGE appropriately. This explicitly opts in to sending recorded speech to Deepgram, with Gemini fallback if live transcription fails or returns nothing. The optional provider requires separate access. The microphone streams locally to FastAPI in both modes.
5. Gemini TTS uses the asynchronous Interactions streaming API with raw 24 kHz PCM. If the configured model only supports unary generation, try TTS_STREAM=0 for sentence-by-sentence generation. Check the stage and status in the backend log. A failed voice response falls back to text. A separate backend AI server is unnecessary.

## Tests and measurement

From a fresh PowerShell at the project root, with the demo server running, run .\.venv\Scripts\python.exe backend\smoke.py. For a live team server run .\.venv\Scripts\python.exe backend\measure.py and confirm the provider call. The benchmark also accepts a 16 kHz mono 16-bit WAV path. Its clock measures audio_end through first packet receipt. The UI estimates last voiced frame through scheduled playback. It includes the silence delay and estimated output latency. Test several short questions with headphones and record the median and slowest time. Compare like-for-like intervals. The 1,500 ms target must be verified against live services.

The optional browser regression needs both local servers stopped and ports 8000 and 5173 free. In frontend run npm.cmd run build and npm.cmd run lint. From the project root run:

~~~powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe tests\browser.py
~~~

The browser test uses an oscillator, local demo server and mock input. The AI adapter test mocks provider calls. For standalone live testing under ai-layer use test_ai.py, test_llm.py, test_tts.py or test_pipeline.py. The audio scripts use a supplied WAV path, local test_audio.wav or bundled sample-question.wav, in that order. The bundled question was synthesized offline with Flite. Standalone live scripts use paid services and can write WAV outputs.

See HANDOFF.md for architecture, changed files and test coverage.
