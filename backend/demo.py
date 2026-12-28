"""Offline test doubles. One pair of binary frames simulates one utterance."""
import asyncio
import io
import wave


async def transcribe(frames):
    final = False
    async for frame in frames:
        yield ("Hello backend" if final else "Hello", final)
        final = not final


async def generate_response(text):
    return "Demo reply to " + text


async def generate_speech(text):
    await asyncio.sleep(0.1)  # test interruption before audio
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", ""))
        wav.writeframes((b'\x00\x08' * 16 + b'\x00\xf8' * 16) * 100)
    return buf.getvalue()
