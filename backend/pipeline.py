import asyncio
import base64
import inspect
import io
import wave
import logging
import os
import sys
from pathlib import Path
from time import perf_counter

mode = os.getenv("AI_MODE") or "demo"
if mode == "team":
    sys.path.append(str(Path(__file__).resolve().parents[1] / "ai-layer"))
    from stt import transcribe_audio
    from llm import generate_response as answer_sync
    from tts import generate_speech as speech_sync

    async def generate_response(text):
        return await asyncio.to_thread(answer_sync, text)

    async def generate_speech(text):
        pcm = await asyncio.to_thread(speech_sync, text)
        if not pcm or len(pcm) % 2:
            raise ValueError("Invalid PCM")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setparams((1, 2, 24000, 0, "NONE", ""))
            wav.writeframes(pcm)
        return buf.getvalue()

elif mode == "demo":
    from demo import transcribe, generate_response, generate_speech
else:
    raise ValueError("AI_MODE must be demo or team")


async def chunks(result):
    if inspect.isawaitable(result):
        result = await result
    if hasattr(result, "__aiter__"):
        async for item in result:
            if item:
                yield item
    elif result:
        yield result


async def chat(text):
    return "".join([part async for part in chunks(generate_response(text))])


async def respond(text, send, ended):
    # Stream text while a single ordered worker synthesizes sentences.
    queue = asyncio.Queue()

    async def produce():
        pending = ""
        async for part in chunks(generate_response(text)):
            await send("assistant_text", text=part)
            pending += part
            if pending.rstrip().endswith((".", "!", "?", "।")):
                queue.put_nowait(pending)
                pending = ""
        if pending.strip():
            queue.put_nowait(pending)
        queue.put_nowait(None)

    async def speak():
        first = True
        while (sentence := await queue.get()) is not None:
            async for data in chunks(generate_speech(sentence)):
                await send("assistant_audio", mime_type="audio/wav",
                           audio=base64.b64encode(data).decode())
                if first and ended is not None:
                    ms = (perf_counter() - ended) * 1000
                    logging.getLogger("uvicorn.error").info(
                        "mode=%s first_audio_ms=%.2f", mode, ms)
                first = False
        if first:
            raise ValueError("No speech generated")

    async with asyncio.TaskGroup() as group:
        group.create_task(produce())
        group.create_task(speak())
    await send("assistant_done")
