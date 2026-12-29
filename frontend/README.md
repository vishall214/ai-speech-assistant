# Real-Time Speech Conversation Bot — Frontend MVP

## 1. Requirements
- Install Node.js (LTS) from https://nodejs.org/
- Your FastAPI backend should be running.
- Microphone access works on `localhost` or HTTPS.

## 2. Start the React app
Open this project folder in VS Code, then run in the terminal:

```bash
npm install
```

Create a `.env` file by copying `.env.example`, then set the backend URLs:

```env
VITE_WS_URL=ws://localhost:8000/ws/voice
VITE_TEXT_API_URL=http://localhost:8000/chat
```

Start the frontend:

```bash
npm run dev
```

Open the local URL printed by Vite, usually `http://localhost:5173`.

## 3. IMPORTANT: agree the backend contract
The assignment says event names and audio format must be agreed with backend/STT teams. This sample uses an **example contract only** so the UI code has a clear integration point. Do not assume it matches your actual backend.

Example frontend WebSocket JSON messages:
- `{ "type": "start_session", "mimeType": "audio/webm;codecs=opus" }`
- `{ "type": "audio", "audio": "<base64>", "mimeType": "audio/webm;codecs=opus" }`
- `{ "type": "stop_session" }`
- `{ "type": "interrupt" }`

Example backend events:
- `{ "type": "ready" }`
- `{ "type": "partial_transcript", "text": "hello" }`
- `{ "type": "final_transcript", "text": "hello bot" }`
- `{ "type": "assistant_text", "text": "Hi there" }`
- `{ "type": "assistant_audio", "audio": "<base64>", "mimeType": "audio/webm" }`
- `{ "type": "response_finished" }`
- `{ "type": "interrupted" }`
- `{ "type": "error", "message": "..." }`

Text endpoint example:
- `POST /chat`
- Request JSON: `{ "message": "Hello" }`
- Response JSON: `{ "reply": "Hello! How can I help?" }`

Update `src/App.jsx` to use your team's exact event names, payload fields, audio encoding/sample rate, and text endpoint response. The current example sends MediaRecorder WebM/Opus chunks as base64 JSON. If the backend expects PCM16/WAV or binary WebSocket frames, this audio sender must be changed accordingly.

## 4. MVP notes
- Start listening asks for microphone permission.
- Stop listening ends microphone capture.
- Interrupt stops local audio playback and sends an interrupt event.
- Typed chat uses the HTTP endpoint.
- Streaming audio is represented as one base64 audio event in this starter. If your backend streams multiple audio chunks, adapt the handler to queue/play chunks in order and clear that queue on interrupt.

## 5. Test checklist
- [ ] `npm run dev` starts.
- [ ] Microphone permission prompt appears.
- [ ] Backend receives audio in its agreed format.
- [ ] Partial/final transcript events update the page.
- [ ] Assistant text appears.
- [ ] Assistant audio plays.
- [ ] Interrupt stops playback and backend generation.
- [ ] Typed message receives a backend response.

The checklist cannot be confirmed until this project is run against your actual backend and its agreed API/WebSocket contract.
