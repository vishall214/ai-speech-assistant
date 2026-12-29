from pathlib import Path
import sys

here = Path(__file__).resolve().parent
default = here / "test_audio.wav"
sample = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else (default if default.exists() else here / "sample-question.wav")
)
print("Audio source:", sample)

from stt import transcribe_audio


with sample.open("rb") as file:
    audio_bytes = file.read()

print("Sending audio to Gemini...")

transcript = transcribe_audio(audio_bytes, mime_type="audio/wav")

print("\nRecognized text:")
print(transcript)
