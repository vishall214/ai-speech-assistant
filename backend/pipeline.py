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
router = None
if mode == "team":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ai-layer"))
    from local_speech import Router
    import usage

    router = Router()
    recognize = router.recognize
    from llm import stream_response

    stream_speech = router.speak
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


def elapsed(start):
    return round((perf_counter() - start) * 1000)


def failure(stage, exc):
    # Never log user messages, audio, authorization headers or provider response bodies.
    detail = str(exc).strip()
    if len(detail) > 300:
        detail = detail[:300]
    log.warning(
        "%s failed (%s, detail=%s, status=%s)",
        stage,
        type(exc).__name__,
        detail or "none",
        getattr(exc, "status_code", getattr(exc, "code", None)),
    )


async def chat(text, history=()):
    async with asyncio.timeout(35):
        answer = "".join([p async for p in stream_response(text, history)]).strip()
        if not answer:
            raise ValueError("Empty response")
        return answer


async def timed_speech(text):
    from contextlib import aclosing

    async with aclosing(stream_speech(text)) as it:
        async with asyncio.timeout(
            float(os.getenv("TTS_FIRST_AUDIO_TIMEOUT_MS", "8000")) / 1000
        ):
            first = await anext(it, None)
        if first is not None:
            yield first
            async for part in it:
                yield part


async def respond(text, history, emit, start, metrics):
    """Overlap model generation and synthesis. One ordered audio worker per turn."""
    queue = asyncio.Queue()
    llm_start = perf_counter()
    billing = {}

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
            if router and usage.last.get():
                billing.update(usage.last.get())
            metrics["llm_ms"] = elapsed(llm_start)
            if "first_token_ms" not in metrics:
                raise ValueError("Empty answer")
        except Exception as exc:
            failure("LLM", exc)
            queue.put_nowait(False)
        finally:
            queue.put_nowait(None)

    producer = asyncio.create_task(produce())
    muted = False
    count = 0
    try:
        while (sentence := await queue.get()) is not None:
            if sentence is False:
                await emit("error", message="Answer generation failed. Please retry.")
                return
            count += 1
            metrics.setdefault("first_phrase_ms", elapsed(llm_start))
            await emit("assistant_text", text=sentence, segment=count)
            if muted:
                await emit("text_only", text=sentence, segment=count)
                continue
            began = perf_counter()
            first = True
            try:
                async with asyncio.timeout(
                    float(os.getenv("TTS_TOTAL_TIMEOUT_MS", "25000")) / 1000
                ):
                    async for data in timed_speech(sentence):
                        pcm, rate = data if isinstance(data, tuple) else (data, 24000)
                        if not pcm:
                            continue
                        audio = base64.b64encode(wav(pcm, rate)).decode()
                        metrics.setdefault("tts_first_ms", elapsed(began))
                        metrics.setdefault("first_audio_ms", elapsed(start))
                        await emit(
                            "assistant_audio",
                            provider=router.last_tts.get() if router else "demo",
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
        await emit("assistant_done", metrics=metrics, usage=billing)
    finally:
        producer.cancel()
        await asyncio.gather(producer, return_exceptions=True)
