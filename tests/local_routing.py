"""No credentials or model files required. Verify fallback boundaries."""

import asyncio, os, sys
from pathlib import Path
from unittest.mock import AsyncMock, Mock
from types import SimpleNamespace

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "ai-layer"))
os.environ.update(
    STT_PROVIDER="faster_whisper", TTS_PROVIDER="piper", GEMINI_FALLBACK_ENABLED="false"
)
from local_speech import Router, Unavailable


async def main():
    r = Router()
    sample = (root / "frontend/public/test-speech.wav").read_bytes()

    async def cloud_tts(text):
        yield b"12"

    fake = SimpleNamespace(
        recognize=AsyncMock(return_value="fallback"), stream_speech=cloud_tts
    )
    r.cloud = Mock(return_value=fake)
    try:
        try:
            await r.recognize(sample, "audio/wav")
        except Unavailable:
            pass
        else:
            raise AssertionError("Missing model must fail with fallback off")
        r.cloud.assert_not_called()
        r.fallback = True
        assert await r.recognize(b"bad input", "audio/wav") == ""
        r.cloud.assert_not_called()
        assert await r.recognize(sample, "audio/wav") == "fallback"
        assert [chunk async for chunk in r.speak("hello")] == [(b"12", 24000)]

        def broken(_):
            yield (b"12", 22050)
            raise Unavailable()

        r.chunks = broken
        try:
            [chunk async for chunk in r.speak("hello")]
        except Unavailable:
            pass
        else:
            raise AssertionError("Do not repeat partially played speech")
        assert r.cloud.call_count == 2

        async def blocked(*args):
            await asyncio.sleep(30)

        r.recorder.run = blocked
        task = asyncio.create_task(r.recognize(sample, "audio/wav"))
        await asyncio.sleep(0)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        assert task.cancelled() and r.cloud.call_count == 2
    finally:
        r.close()
    print("Fallback, invalid audio, partial synthesis and cancellation checks passed")


asyncio.run(main())
