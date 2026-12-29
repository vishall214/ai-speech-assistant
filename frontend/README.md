# Speech Conversation frontend

The project has one interface: this React app. The standalone prototypes in
`voice-testing` have been retired.

## Run locally

Start the FastAPI backend from `backend`:

```powershell
..\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000
```

In another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. The host matches the backend's configured
`FRONTEND_ORIGIN` so its WebSocket origin check accepts the connection.

The optional `VITE_WS_URL` and `VITE_CHAT_URL` values in `.env` override the
default local backend addresses. Keep provider credentials in the backend or
AI-layer environment files; never add them to frontend configuration.

## Backend contract

- Voice WebSocket: `/ws/voice`
- Start message: `{"type":"start_session","mime_type":"audio/webm"}`
- Voice input: one complete WebM binary message per turn, up to 8 MiB
- Text input: `{"type":"text_message","text":"..."}`
- Interrupt: `{"type":"interrupt"}`
- Text fallback: `POST /api/chat` with `{"message":"..."}`
- Assistant audio: ordered base64 WAV messages

The frontend queues speech output, clears playback on interruption or a new
turn, and keeps text chat available if the voice socket is offline.
