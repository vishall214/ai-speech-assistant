
import wave
from tts import generate_speech

text = "Hello! Welcome to my real-time conversational AI assistant."

print("Generating speech using Gemini...")

audio_bytes = generate_speech(text)

# Gemini returns raw PCM audio.
# Save it as a WAV file.
with wave.open("response.wav", "wb") as wav_file:
    wav_file.setnchannels(1)
    wav_file.setsampwidth(2)
    wav_file.setframerate(24000)
    wav_file.writeframes(audio_bytes)

print("Speech generated successfully!")
print("Saved as response.wav")
