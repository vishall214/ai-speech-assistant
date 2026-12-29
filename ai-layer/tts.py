import base64, io, wave
import os
from settings import gemini


class _LazyClient:
    def __init__(self):
        self._client = None

    def __getattr__(self, name):
        if self._client is None:
            self._client = gemini()
        return getattr(self._client, name)


client = _LazyClient()


def request(text):
    from google.genai import types

    if not text.strip():
        raise ValueError("Empty answer")
    return dict(
        model=os.getenv("GEMINI_TTS_MODEL") or "gemini-3.8-flash-tts",
        contents=text,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=os.getenv("VOICE_NAME") or "Kore"
                    )
                )
            ),
        ),
    )


def parts(response):
    for candidate in (response.candidates or [])[:1]:
        for part in getattr(candidate.content, "parts", None) or []:
            if part.inline_data and part.inline_data.data:
                data = part.inline_data.data
                if data.startswith(b"RIFF") and data[8:12] == b"WAVE":
                    with wave.open(io.BytesIO(data)) as f:
                        if f.getparams()[:3] != (1, 2, 24000):
                            raise ValueError("Expected 24 kHz mono PCM16")
                        data = f.readframes(f.getnframes())
                yield data


def generate_speech(text):
    data = b"".join(parts(client.models.generate_content(**request(text))))
    if not data:
        raise ValueError("Missing speech")
    return data


async def stream_speech(text):
    args = request(text)
    if os.getenv("TTS_STREAM", "1") == "0":
        result = await client.aio.models.generate_content(**args)
        for data in parts(result):
            yield data
        return
    stream = await client.aio.interactions.create(
        model=args["model"],
        input=[{"type": "user_input", "content": [{"type": "text", "text": text}]}],
        response_format={"type": "audio"},
        generation_config={
            "speech_config": [{"voice": os.getenv("VOICE_NAME") or "Kore"}]
        },
        stream=True,
        store=False,
    )
    remainder = b""
    try:
        async for event in stream:
            if event.event_type == "step.delta" and event.delta.type == "audio":
                data = remainder + base64.b64decode(event.delta.data)
                even = len(data) - len(data) % 2
                if even:
                    yield data[:even]
                remainder = data[even:]
            elif event.event_type in ("error", "interaction.failed"):
                raise ValueError("Speech stream failed")
        if remainder:
            raise ValueError("Truncated speech")
    finally:
        close = getattr(stream, "aclose", None) or stream.close
        await close()
