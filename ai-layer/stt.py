
import os
from dotenv import load_dotenv
from google import genai
from google.genai import types

# Load API keys and settings from .env
load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_STT_MODEL = os.getenv(
    "GEMINI_STT_MODEL",
    "gemini-transcribe-1"
)

if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY is missing from .env")

# Connect to Gemini
client = genai.Client(api_key=GEMINI_API_KEY)


def transcribe_audio(audio_bytes: bytes, mime_type: str) -> str:
    """
    Convert audio bytes into text using Gemini.

    audio_bytes: The recorded audio data.
    mime_type: Audio format, for example audio/wav or audio/webm.

    Returns: Recognized text.
    """

    if not audio_bytes:
        raise ValueError("Audio file is empty")

    response = client.models.generate_content(
        model=GEMINI_STT_MODEL,
        contents=[
            types.Part.from_bytes(
                data=audio_bytes,
                mime_type=mime_type
            )
        ],
        config=types.GenerateContentConfig(
            audio_transcription_config=types.AudioTranscriptionConfig(
                mode="VERBATIM"
            )
        )
    )

    transcript = response.text

    if not transcript:
        raise ValueError("Gemini did not return a transcript")

    return transcript.strip()
