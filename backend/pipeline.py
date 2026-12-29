import asyncio
import base64
import io
import logging
import os
import re
import sys
import wave
from pathlib import Path
from time import perf_counter

log = logging.getLogger("uvicorn.error")
mode = (os.getenv("AI_MODE") or "demo").strip()
if mode == "team":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ai-layer"))
    from stt import recognize
    from llm import stream_response
    from tts import stream_speech
elif mode == "demo":
    from demo import recognize, stream_response, stream_speech
else:
    raise ValueError("AI_MODE must be demo or team")


def wav(data, rate):
    if not data or len(data) % 2:
        raise ValueError("Invalid PCM")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setparams((1, 2, rate, 0, "NONE", ""))
        out.writeframes(data)
    return buf.getvalue()


def validate_audio(data, mime):
    if mime != "audio/wav":
        return True
    if not data or len(data) < 44:
        return False
    try:
        with wave.open(io.BytesIO(data), "rb") as source:
            channels, width, rate, frames, _, _ = source.getparams()
            if channels != 1 or width != 2 or rate != 16000 or frames < 16000 * 0.15:
                return False
            pcm = source.readframes(frames)
    except (wave.Error, EOFError):
        return False
    if len(pcm) != frames * 2:
        return False
    if not any(pcm):
        return False
    voiced = 0
    frame_count = 0
    for offset in range(0, len(pcm) - 1, 640):
        block = pcm[offset:offset + 640]
        if len(block) < 640:
            break
        rms = sum(
            (int.from_bytes(block[i:i + 2], "little", signed=True) / 32768) ** 2
            for i in range(0, len(block), 2)
        ) / 320
        rms = rms ** 0.5
        frame_count += 1
        if rms >= 0.012:
            voiced += 1
    return frame_count > 0 and voiced / frame_count >= 0.10


def elapsed(start):
    return round((perf_counter() - start) * 1000)


def failure(stage, exc):
    # Never log user messages, audio, authorization headers or provider response bodies.
    log.warning(
        "%s failed (%s, status=%s)",
        stage,
        type(exc).__name__,
        getattr(exc, "status_code", getattr(exc, "code", None)),
    )


async def chat(text, history=()):
    async with asyncio.timeout(35):
        answer = "".join([p async for p in stream_response(text, history)]).strip()
        if not answer:
            raise ValueError("Empty response")
        return answer


async def respond(text, history, emit, start, metrics):
    """Overlap model generation and synthesis. One ordered audio worker per turn."""
    queue = asyncio.Queue()
    llm_start = perf_counter()

    async def produce():
        pending = ""
        try:
            async for token in stream_response(text, history):
                metrics.setdefault("first_token_ms", elapsed(llm_start))
                pending += token
                # Prefer punctuation, but limit how long a run-on sentence can delay TTS.
                if (
                    len(pending.strip()) >= 12
                    and re.search(r"[.!?。！？।]\s*$", pending)
                ) or len(pending) > 165:
                    cut = (
                        len(pending)
                        if len(pending) <= 165
                        else pending.rfind(" ", 0, 166)
                    )
                    if cut > 0:
                        queue.put_nowait(pending[:cut])
                        pending = pending[cut:]
            if pending.strip():
                queue.put_nowait(pending)
            metrics["llm_ms"] = elapsed(llm_start)
            if "first_token_ms" not in metrics:
                raise ValueError("Empty answer")
        except Exception as exc:
            failure("LLM", exc)
            queue.put_nowait(("error", exc))
        finally:
            queue.put_nowait(None)

    producer = asyncio.create_task(produce())
    muted = False
    count = 0
    try:
        while (sentence := await queue.get()) is not None:
            if isinstance(sentence, tuple) and sentence[0] == "error":
                exc = sentence[1]
                code = getattr(exc, "code", None) or "LLM_FAILED"
                await emit(
                    "error",
                    code=code,
                    message="Answer generation failed. Please retry.",
                    recoverable=True,
                )
                return
            count += 1
            await emit("assistant_text", text=sentence, segment=count)
            if muted:
                await emit("text_only", text=sentence, segment=count)
                continue
            began = perf_counter()
            first = True
            try:
                first_timeout = int(os.getenv("TTS_FIRST_AUDIO_TIMEOUT_MS") or "8000") / 1000
                total_timeout = int(os.getenv("TTS_TOTAL_TIMEOUT_MS") or "25000") / 1000
                async with asyncio.timeout(total_timeout):
                    audio_iterator = stream_speech(sentence)
                    iterator = audio_iterator.__aiter__()
                    async with asyncio.timeout(first_timeout):
                        try:
                            pcm = await iterator.__anext__()
                        except StopAsyncIteration:
                            pcm = None
                    if pcm:
                        audio = base64.b64encode(wav(pcm, 24000)).decode()
                        metrics.setdefault("tts_first_ms", elapsed(began))
                        metrics.setdefault("first_audio_ms", elapsed(start))
                        await emit(
                            "assistant_audio",
                            audio=audio,
                            mime_type="audio/wav",
                            segment=count,
                            caption=sentence if first else "",
                            metrics=metrics.copy(),
                        )
                        first = False
                    async for pcm in iterator:
                        if not pcm:
                            continue
                        audio = base64.b64encode(wav(pcm, 24000)).decode()
                        metrics.setdefault("tts_first_ms", elapsed(began))
                        metrics.setdefault("first_audio_ms", elapsed(start))
                        await emit(
                            "assistant_audio",
                            audio=audio,
                            mime_type="audio/wav",
                            segment=count,
                            caption=sentence if first else "",
                            metrics=metrics.copy(),
                        )
                        first = False
                if first:
                    raise ValueError("Empty audio")
            except Exception as exc:
                failure("TTS", exc)
                muted = True
                await emit("text_only", text=sentence if first else "", segment=count)
        if not count:
            await emit("error", message="Empty answer. Please retry.")
            return
        metrics["total_ms"] = elapsed(start)
        log.info("mode=%s timings=%s", mode, metrics)
        await emit("assistant_done", metrics=metrics)
    finally:
        producer.cancel()
        await asyncio.gather(producer, return_exceptions=True)
