# Backend Team — Real-Time Speech Bot (MVP)

## Your goal

Build a small FastAPI backend that connects the React frontend to the AI layer.

The backend receives audio from the frontend, sends it to speech recognition, passes recognized text to the AI, gets the generated speech, and sends the result back to the frontend.

You are responsible for:
- FastAPI setup.
- WebSocket connection with the frontend.
- Receiving microphone audio.
- Connecting the AI-layer functions.
- Sending transcripts and responses to the frontend.
- Handling basic interruption.
- Providing a text-chat endpoint.
- Measuring basic response latency.

Keep the code simple. Do not build a large production architecture.

## 1. Recommended tools

- Python
- FastAPI
- Uvicorn
- WebSockets
- The AI-layer code provided by the AI team

## 2. Suggested folder structure

```text
backend/
├── main.py
├── requirements.txt
├── .env
└── README.md
```

You can split the code into a few files if needed, but a simple structure is enough.

## 3. Create the backend

Set up FastAPI and provide:

```text
GET /health
```

This should return a simple message confirming that the backend is running.

Start the backend locally using:

```bash
uvicorn main:app --reload --port 8000
```

Keep API keys in the backend/AI-layer environment configuration. Never put them in React.

## 4. WebSocket connection

Create this endpoint:

```text
/ws/voice
```

The frontend will connect to it and send microphone audio.

The backend should:
1. Accept the WebSocket connection.
2. Receive the audio data.
3. Forward the audio to the AI team's STT function.
4. Receive partial and final transcripts.
5. Send transcript updates to the frontend.
6. When the user finishes speaking, pass the final text to the LLM.
7. Send the generated response to TTS.
8. Send response text and audio back to the frontend.

Use the exact audio format and function names agreed with the AI team.

## 5. Agree on simple messages

Use a common set of event names across all three teams.

**Frontend to backend:**

```json
{"type":"start_session"}
{"type":"interrupt"}
{"type":"text_message","text":"What is artificial intelligence?"}
{"type":"stop_session"}
```

Microphone audio can be sent as binary WebSocket data.

**Backend to frontend:**

```json
{"type":"session_ready"}
{"type":"transcript_partial","text":"What is"}
{"type":"transcript_final","text":"What is artificial intelligence?"}
{"type":"assistant_text","text":"Artificial intelligence is..."}
{"type":"assistant_audio","audio":"BASE64_AUDIO_DATA"}
{"type":"assistant_done"}
{"type":"interrupted"}
{"type":"error","message":"Something went wrong"}
```

These are suggested MVP event names. Finalize the exact format, including audio MIME type, with the frontend and AI teams before coding. Keep the same format everywhere.

## 6. Connect the AI layer

The AI team should provide three functions or modules:

- STT: audio input → recognized text.
- LLM: recognized text → AI response.
- TTS: AI response text → audio.

Your job is to connect them in this order:

```text
Frontend microphone
       |
       v
FastAPI WebSocket
       |
       v
STT — Speech to Text
       |
       v
LLM — Generate Answer
       |
       v
TTS — Generate Voice
       |
       v
FastAPI WebSocket
       |
       v
Frontend plays response
```

Do not recreate the AI team's provider integrations. Import and call their functions.

For the real-time requirement, forward partial transcripts and send response text/audio as soon as the AI layer makes them available. Avoid waiting for the entire conversation pipeline to finish if the selected providers support streaming.

## 7. Interruption

Implement basic interruption:

1. Receive an interrupt message from the frontend.
2. Stop the active response-generation task if possible.
3. Stop sending audio for that response.
4. Tell the frontend that the response was interrupted.
5. Allow the next user turn.

The frontend should stop its current audio playback immediately. Both sides need to handle interruption.

If the provider cannot cancel instantly, make sure late audio from the old response is not played after the new response begins.

## 8. Text-chat endpoint

Create a simple endpoint:

```text
POST /api/chat
```

Example request:

```json
{
  "message": "Explain machine learning simply."
}
```

Pass the message to the AI team's LLM function and return the response as text. This is the fallback when voice mode is unavailable.

## 9. Basic latency measurement

Measure the time between:
- The user finishing their speech (as reported by STT/end-of-speech).
- The first assistant audio being sent back to the frontend.

The assignment gives a target of **under 1.5 seconds**.

For the MVP:
- Record the actual time.
- Display or log it.
- Try to reduce unnecessary delays.
- Report your measured result honestly, even if it is above 1.5 seconds.

Do not spend time building a complex monitoring dashboard.

## 10. Basic testing checklist

- [ ] FastAPI starts successfully.
- [ ] `/health` works.
- [ ] Frontend can connect to the WebSocket.
- [ ] Backend receives microphone audio.
- [ ] Audio reaches the STT function.
- [ ] Transcript reaches the frontend.
- [ ] Final transcript reaches the LLM.
- [ ] LLM response reaches TTS.
- [ ] Audio reaches the frontend and plays.
- [ ] Interrupt request stops the current response as far as supported.
- [ ] Text-chat endpoint works.
- [ ] Response latency is measured.

## 11. What to hand over

- Working FastAPI source code.
- `requirements.txt`.
- `.env.example` with variable names only.
- Instructions to start the backend.
- The agreed WebSocket message format.
- Confirmation that the checklist works with the real frontend and AI layer.

**You are finished when the frontend can use your backend to complete a voice conversation and a typed conversation.**
