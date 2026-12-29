"""Offline fixtures. Never send audio outside the machine."""

import asyncio
import math
import struct


async def recognize(data, mime):
    return "Hello backend"


async def stream_response(text, history):
    yield "Demo reply to " + text


async def stream_speech(text):
    await asyncio.sleep(0.32)
    for freq in (440, 600):
        yield b"".join(
            struct.pack(
                "<h",
                int(
                    1800
                    * math.sin(i * freq * math.tau / 24000)
                    * math.sin(i * math.pi / 12000)
                ),
            )
            for i in range(12000)
        )
