
from stt import transcribe_audio

# Change this filename to your audio file
audio_file = "test_audio.wav"

with open(audio_file, "rb") as file:
    audio_bytes = file.read()

print("Sending audio to Gemini...")

transcript = transcribe_audio(
    audio_bytes,
    mime_type="audio/wav"
)

print("\nRecognized text:")
print(transcript)
