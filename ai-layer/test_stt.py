import os
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch
import asyncio

os.environ.setdefault("GEMINI_API_KEY", "offline")

import stt


def test_extracts_audio_transcription_and_deduplicates():
    response = Obj(
        candidates=[
            Obj(
                content=Obj(
                    parts=[
                        Obj(audio_transcription=Obj(text="Hello"), text=None),
                        Obj(audio_transcription=None, text="Hello"),
                        Obj(audio_transcription=Obj(text="world"), text=None),
                    ]
                )
            )
        ]
    )
    assert stt.extract_transcript(response) == "Hello world"


def test_extracts_plain_text_fallback():
    assert stt.extract_transcript(Obj(candidates=[], text="Question")) == "Question"


def test_empty_transcription():
    response = Obj(
        candidates=[
            Obj(content=Obj(parts=[Obj(audio_transcription=Obj(text=""), text=None)]))
        ]
    )
    assert stt.extract_transcript(response) == ""


def test_temporary_429_and_quota_classification():
    temporary = stt.STTError("STT_RATE_LIMIT", "temporary", 12, True)
    assert temporary.code == "STT_RATE_LIMIT"
    err = stt.classify_error(
        Obj(code=429, status="RESOURCE_EXHAUSTED", message="daily quota exhausted")
    )
    assert err.code == "STT_QUOTA_EXHAUSTED"
    assert not err.recoverable


def test_cooldown_prevents_duplicate_provider_calls():
    async def run():
        stt.cooldown_until = stt.time.monotonic() + 30
        with patch.object(
            stt.client.aio.models,
            "generate_content",
            new=AsyncMock(),
        ) as provider:
            try:
                await stt.recognize(b"audio", "audio/wav")
            except stt.STTError as err:
                assert err.code == "STT_RATE_LIMIT"
            provider.assert_not_awaited()
        stt.cooldown_until = 0

    asyncio.run(run())


if __name__ == "__main__":
    test_extracts_audio_transcription_and_deduplicates()
    test_extracts_plain_text_fallback()
    test_empty_transcription()
    test_temporary_429_and_quota_classification()
    test_cooldown_prevents_duplicate_provider_calls()
    print("STT extraction and rate-limit checks passed")
