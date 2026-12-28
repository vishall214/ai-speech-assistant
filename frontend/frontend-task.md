# Frontend Team — Real-Time Speech Bot (MVP)

## Your goal

Build a simple React website where a user can speak to an AI bot and hear its reply. The interface should make it easy to demonstrate the project to a lecturer or audience.

You are responsible for:
- A simple chat/voice interface.
- Capturing microphone audio.
- Sending audio to the backend.
- Showing the recognized words.
- Displaying the AI's reply.
- Playing the bot's voice response.
- Letting the user interrupt the bot.
- Providing a text input if voice is unavailable.

Do not build a complicated design or production-level frontend. A clean, working page is enough.

## 1. Recommended tools

- React + Vite
- JavaScript or TypeScript (choose whichever the team is comfortable with)
- Browser microphone APIs
- WebSocket connection to FastAPI
- Basic CSS

Do not connect directly to the STT, LLM or TTS provider from React. The backend should handle those services.

## 2. What to build

Create one page containing:

1. **Title:** Real-Time Speech Conversation Bot.
2. **Conversation area:** Show user messages and bot replies.
3. **Microphone button:** Start/stop listening.
4. **Live transcript:** Show the words recognized from the user's speech, including partial text if available.
5. **Bot status:** Show simple states such as Listening, Thinking and Speaking.
6. **Audio playback:** Play the bot's spoken response.
7. **Text input:** Allow the user to type a message and receive a text response.
8. **Interrupt button or speech interruption:** Allow the user to stop the bot while it is speaking.

A simple, readable layout is sufficient.

## 3. Microphone and audio

- Ask for microphone permission when the user clicks the microphone button.
- Capture the user's voice.
- Send audio to the backend using the agreed WebSocket connection.
- Follow the audio format agreed with the backend and AI teams.
- Show an error if microphone permission is denied.

For the MVP, use the simplest audio capture method that works with the selected STT provider. If the provider requires a specific sample rate or audio format, make sure the frontend sends that format correctly.

Do not spend time building a custom audio-processing framework.

## 4. Connect to the backend

The backend team should provide the WebSocket address. The suggested local address is:

```text
ws://localhost:8000/ws/voice
```

Agree on these messages with the backend team:

**Frontend sends:**
- Start voice session.
- Audio data.
- Interrupt request.
- Typed message (or send typed messages through the backend HTTP endpoint).
- Stop session.

**Frontend receives:**
- Connection ready.
- Partial transcript.
- Final transcript.
- Assistant response text.
- Assistant audio.
- Response finished.
- Interrupted.
- Error.

Use the exact event names and audio format agreed by all three teams. Do not invent a separate format in the frontend.

## 5. Display and play the response

- Add the recognized user text to the conversation.
- Display the assistant's response.
- Play the assistant's audio when it arrives.
- If the backend streams text/audio in chunks, display or play chunks as they arrive.
- Make sure audio does not continue playing after the user interrupts.

For the MVP, a basic audio player is acceptable. The important thing is that the user can hear the bot's response.

## 6. Interruption (barge-in)

The assignment specifically requires the user to interrupt the bot.

Implement a basic version:
1. While the bot is speaking, the user clicks the interrupt button or starts speaking (if speech detection is implemented).
2. Stop the current audio playback immediately.
3. Clear any queued audio.
4. Send an interrupt message to the backend.
5. Allow the user to give a new instruction.
6. Display and play the new response.

A working interrupt button is the minimum demonstration. If time permits, detect the user's speech automatically while the bot is speaking.

## 7. Text fallback

If voice mode cannot connect:
- Let the user type a message.
- Send it to the backend's text-chat endpoint.
- Display the text response.
- Show a simple message indicating that voice mode is unavailable.

## 8. Basic testing checklist

- [ ] React app starts successfully.
- [ ] Microphone permission works.
- [ ] User can speak into the microphone.
- [ ] Recognized text appears on screen.
- [ ] Bot response appears on screen.
- [ ] Bot response is played as audio.
- [ ] User can stop/interupt bot playback.
- [ ] User can send a typed message.
- [ ] Frontend works with the actual backend, not just sample data.

## 9. What to hand over

- Working React source code.
- Instructions to start the frontend.
- Any required frontend environment variable names in `.env.example`.
- Confirmation that the checklist works.

**You are finished when someone can open the website, speak to the bot, see the transcript, hear the response and interrupt it.**
