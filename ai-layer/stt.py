import os
from settings import gemini, types

client = gemini()


def request(audio, mime):
    if not audio:
        raise ValueError("Empty recording")
    return dict(
        model=os.getenv("GEMINI_STT_MODEL") or "gemini-transcribe-1",
        contents=[types.Part.from_bytes(data=audio, mime_type=mime)],
        config=types.GenerateContentConfig(
            audio_transcription_config=types.AudioTranscriptionConfig(mode="VERBATIM")
        ),
    )


def transcribe_audio(audio_bytes, mime_type):
    return (
        client.models.generate_content(**request(audio_bytes, mime_type)).text or ""
    ).strip()


async def recognize(audio, mime):
    result = await client.aio.models.generate_content(**request(audio, mime))
    return (result.text or "").strip()
