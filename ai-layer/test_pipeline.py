
import wave
from pipeline import process_audio

# Read the test recording
with open("test_audio.wav", "rb") as file:
    audio_bytes = file.read()

print("Starting complete AI pipeline...\n")

# Run all three AI components
result = process_audio(
    audio_bytes=audio_bytes,
    mime_type="audio/wav"
)

# Display recognized text and AI response
print("\n========== FINAL RESULT ==========")

print("User:", result["user_text"])
print("Assistant:", result["assistant_text"])

# Save assistant audio as WAV
with wave.open("pipeline_response.wav", "wb") as wav_file:
    wav_file.setnchannels(result["channels"])
    wav_file.setsampwidth(2)
    wav_file.setframerate(result["sample_rate"])
    wav_file.writeframes(result["audio_bytes"])

print("\nAudio saved as pipeline_response.wav")
print("==================================")
