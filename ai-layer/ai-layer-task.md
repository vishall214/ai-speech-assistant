# AI Layer Team — Real-Time Speech Bot (MVP)

## Your goal

Build the AI part of the project. Your code should understand the user's speech, generate an answer, and turn that answer into a voice response.

You are responsible for three things:

1. **STT (Speech-to-Text):** Convert the user's voice into text.
2. **LLM (Large Language Model):** Understand the text and generate an answer.
3. **TTS (Text-to-Speech):** Convert the answer into audio.

The backend team will call your functions. You do not need to build a frontend or WebSocket server.

Keep the implementation straightforward. The goal is to demonstrate a working voice assistant, not to create a reusable AI platform.

## 1. Recommended tools

A simple suggested combination is:

| Task | Suggested provider |
|---|---|
| Speech-to-Text | Deepgram |
| AI response | OpenAI API |
| Text-to-Speech | ElevenLabs |

You can use Azure alternatives if your team already has access or finds them easier. Choose the providers early and tell the backend team.

Check that your selected providers support the streaming features needed for the assignment.

## 2. Suggested folder structure

```text
ai-layer/
├── stt.py
├── llm.py
├── tts.py
├── requirements.txt
├── .env.example
└── README.md
```

This is enough for an MVP. You can add files if necessary.

## 3. STT — Speech-to-Text

### What to build

Create a function or streaming client that accepts microphone audio and converts it into text.

It should:
- Receive audio from the backend.
- Send the audio to the chosen STT provider.
- Return partial transcripts while the user is speaking, if supported.
- Return the final recognized sentence when the user finishes speaking.
- Indicate when the user has finished speaking, using the provider's endpointing feature if available.

Example:

```text
Audio input:
"Can you explain machine learning?"

Partial transcript:
"Can you explain..."

Final transcript:
"Can you explain machine learning?"
```

The backend needs to know when the final transcript is ready so it can request an AI response.

Use the audio format agreed with the frontend and backend teams. Confirm the provider's expected sample rate and encoding.

## 4. LLM — Generate the AI response

### What to build

Create a function that accepts the recognized text and returns an answer from an LLM.

For example:

```python
async def generate_response(user_text):
    # Call the selected LLM API
    # Return the generated answer
    ...
```

If possible, enable streaming so the backend receives the response as it is generated rather than waiting for the entire answer.

### Voice-friendly prompt

The bot is meant to speak, so its answers should sound natural.

Use a system prompt along these lines:

```text
You are a friendly voice conversation assistant.
Answer questions naturally and clearly.
Keep responses reasonably short.
Use simple language.
Avoid Markdown, tables, headings and bullet points.
Do not make your answers unnecessarily long.
Respond as if you are having a real conversation.
```

The bot should answer general questions, not just a fixed list of questions.

## 5. TTS — Text-to-Speech

### What to build

Create a function that accepts the LLM response and converts it into speech.

For example:

```python
async def generate_speech(text):
    # Send text to the selected TTS provider
    # Return audio data
    ...
```

The backend will send the resulting audio to the frontend, which will play it.

If your TTS provider supports streaming:
- Start producing audio as soon as possible.
- Send audio chunks to the backend as they arrive.
- Do not wait for the entire LLM answer before starting speech generation.

For the MVP, a working generated audio response is the minimum. Streaming audio is preferred because it helps satisfy the real-time requirement.

Tell the backend and frontend teams:
- Which audio format you return (for example MP3).
- Whether the audio is returned as one file or multiple chunks.
- How the audio should be sent to the browser.

Test that the browser can actually play the returned audio.

## 6. Connect your three components

The overall AI flow should be:

```text
User microphone audio
        |
        v
STT — Convert speech to text
        |
        v
LLM — Generate an answer
        |
        v
TTS — Convert answer to audio
        |
        v
Return text and audio to backend
```

Keep the functions simple and easy for the backend team to import.

Agree on the exact function names, inputs and outputs with the backend team. For example:

```python
# STT
# Audio stream -> transcript events

# LLM
# User text -> response text (or text stream)

# TTS
# Response text -> audio bytes (or audio stream)
```

Do not let each team assume a different audio format or function signature.

## 7. Basic interruption support

When the user interrupts the bot:
- The backend will tell your AI generation task to stop if possible.
- Stop ongoing LLM generation and TTS work where the provider supports cancellation.
- Do not continue sending old audio after cancellation.

For the MVP, basic task cancellation is enough. Coordinate with the backend team so the old response does not continue after a new user turn starts.

## 8. Latency

The assignment expects the first assistant audio within **1.5 seconds after the user finishes speaking**.

To help achieve this:
- Keep the STT connection ready if using a streaming provider.
- Use an LLM model/API with streaming.
- Keep the first response sentence short.
- Use streaming TTS if available.
- Avoid unnecessary steps between STT, LLM and TTS.

Measure the actual time taken. Report the result honestly; do not claim the target is met without testing.

## 9. Basic testing checklist

- [ ] STT accepts microphone audio.
- [ ] STT returns understandable text.
- [ ] Partial transcript is available if supported.
- [ ] STT identifies the end of the user's speech.
- [ ] LLM generates a relevant answer.
- [ ] LLM answers sound natural when spoken.
- [ ] TTS converts the answer into audio.
- [ ] Audio format is compatible with the frontend.
- [ ] Streaming is enabled where supported.
- [ ] Ongoing generation can be stopped where supported.
- [ ] The backend can call all three components successfully.

## 10. What to hand over

- Working STT, LLM and TTS code.
- `requirements.txt`.
- `.env.example` listing required key names (never commit real API keys).
- Simple instructions to install and run your code.
- Exact function names and how the backend should call them.
- Audio format details.
- A small demonstration showing speech converted to text and an AI answer converted to audio.

**You are finished when the backend can call your AI functions and successfully turn a user's spoken question into a spoken AI answer.**
