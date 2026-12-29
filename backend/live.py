"""Optional live partial transcripts. A stream lives for exactly one utterance."""

import asyncio
import json
import os
from urllib.parse import urlencode
from websockets.asyncio.client import connect


async def transcribe(queue, partial):
    options = urlencode(
        dict(
            model="nova-3",
            language=os.getenv("STT_LANGUAGE") or "en",
            encoding="linear16",
            sample_rate=16000,
            channels=1,
            interim_results="true",
            smart_format="true",
        )
    )
    headers = {"Authorization": "Token " + os.environ["DEEPGRAM_API_KEY"]}
    async with connect(
        "wss://api.deepgram.com/v1/listen?" + options,
        additional_headers=headers,
        open_timeout=5,
        close_timeout=1,
    ) as ws:

        async def upload():
            while (chunk := await queue.get()) is not None:
                await ws.send(chunk)
            await ws.send(json.dumps({"type": "CloseStream"}))

        sender = asyncio.create_task(upload())
        final = []
        try:
            async for raw in ws:
                event = json.loads(raw)
                if event.get("type") != "Results":
                    continue
                text = event["channel"]["alternatives"][0]["transcript"].strip()
                if text:
                    await partial(" ".join([*final, text]))
                    if event.get("is_final"):
                        final.append(text)
            await sender
            return " ".join(final)
        finally:
            sender.cancel()
            await asyncio.gather(sender, return_exceptions=True)
