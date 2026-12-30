import asyncio
import os
import random
import time
from settings import gemini

semaphore = asyncio.Semaphore(int(os.getenv("STT_CONCURRENT_REQUESTS") or "2"))
cooldown_until = 0.0
rate_limit_failures = 0


class _LazyClient:
    def __init__(self):
        self._client = None

    def __getattr__(self, name):
        if self._client is None:
            self._client = gemini()
        return getattr(self._client, name)


client = _LazyClient()


class STTError(Exception):
    def __init__(self, code, message, retry_after=None, recoverable=True):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after
        self.recoverable = recoverable


def extract_transcript(response):
    candidates = getattr(response, "candidates", None) or []
    texts = []
    transcriptions = []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        for part in getattr(content, "parts", None) or []:
            transcription = getattr(part, "audio_transcription", None)
            if transcription is not None:
                text = getattr(transcription, "text", None)
                if isinstance(text, str) and text.strip():
                    transcriptions.append(text.strip())
            text = getattr(part, "text", None)
            if isinstance(text, str) and text.strip():
                texts.append(text.strip())
    if not candidates:
        fallback = getattr(response, "text", None)
        if isinstance(fallback, str) and fallback.strip():
            texts.append(fallback.strip())
    result = transcriptions or texts
    return " ".join(dict.fromkeys(result)).strip()


def _status(exc):
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    status = str(getattr(exc, "status", "") or "").upper()
    return code, status


def classify_error(exc):
    code, status = _status(exc)
    message = str(getattr(exc, "message", "") or "")
    quota_exhausted = (
        code == 429
        and (
            "daily" in message.lower()
            or "per day" in message.lower()
            or "billing" in message.lower()
            or "limit: 0" in message.lower()
        )
    )
    if quota_exhausted:
        return STTError(
            "STT_QUOTA_EXHAUSTED",
            "Voice recognition quota is exhausted. Use text chat or try again later.",
            retry_after=3600,
            recoverable=False,
        )
    if code in (401, 403):
        return STTError(
            "STT_AUTH_FAILED",
            "Voice recognition is not configured correctly.",
            recoverable=False,
        )
    if code == 429 or status == "RESOURCE_EXHAUSTED":
        return STTError(
            "STT_RATE_LIMIT",
            "Voice recognition is temporarily unavailable.",
            retry_after=_retry_after(exc),
            recoverable=True,
        )
    if code is not None or isinstance(exc, (TimeoutError, ConnectionError)):
        return STTError(
            "STT_FAILED",
            "Voice recognition could not process that request.",
            recoverable=True,
        )
    return STTError(
        "STT_FAILED",
        "Voice recognition could not process that request.",
        recoverable=False,
    )


def _retry_after(exc):
    for source in (getattr(exc, "response", None), getattr(exc, "details", None)):
        if source is None:
            continue
        if hasattr(source, "headers"):
            value = source.headers.get("Retry-After")
            if value:
                try:
                    return max(1, int(value))
                except ValueError:
                    pass
        if isinstance(source, dict):
            for item in source.get("details", []) if isinstance(source, dict) else []:
                if isinstance(item, dict):
                    for key in ("retryDelay", "retry_delay", "retryAfter"):
                        value = item.get(key)
                        if isinstance(value, str) and value.endswith("s"):
                            try:
                                return max(1, int(float(value[:-1])))
                            except ValueError:
                                pass
    return 30


async def recognize(audio, mime, latency_budget=1.5):
    global cooldown_until, rate_limit_failures
    if not audio:
        raise STTError("EMPTY_TRANSCRIPT", "No speech detected.", recoverable=True)
    now = time.monotonic()
    if now < cooldown_until:
        raise STTError(
            "STT_RATE_LIMIT",
            "Voice recognition is temporarily unavailable.",
            retry_after=max(1, round(cooldown_until - now)),
            recoverable=True,
        )
    async with semaphore:
        for attempt in range(2):
            try:
                result = await client.aio.models.generate_content(
                    **request(audio, mime)
                )
                rate_limit_failures = 0
                cooldown_until = 0.0
                return extract_transcript(result)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                err = classify_error(exc)
                if err.code == "STT_RATE_LIMIT":
                    rate_limit_failures += 1
                    if rate_limit_failures >= 3:
                        cooldown_until = time.monotonic() + (err.retry_after or 30)
                    if attempt == 0 and err.recoverable:
                        delay = min(
                            err.retry_after or 1,
                            0.75,
                        ) * 0.25
                        await asyncio.sleep(delay + random.uniform(0, 0.15))
                        continue
                raise err


def request(audio, mime):
    from google.genai import types

    if not audio:
        raise ValueError("Empty recording")
    return dict(
        model=os.getenv("GEMINI_STT_MODEL") or "gemini-transcribe-1",
        contents=[types.Part.from_bytes(data=audio, mime_type=mime)],
        config=types.GenerateContentConfig(
            audio_transcription_config=types.AudioTranscriptionConfig(mode="VERBATIM", language_codes=["en-US"])
        ),
    )


def transcribe_audio(audio_bytes, mime_type):
    try:
        result = client.models.generate_content(**request(audio_bytes, mime_type))
        return extract_transcript(result)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        raise classify_error(exc)
