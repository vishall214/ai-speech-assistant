"""Local speech only. Does not call Claude or Gemini."""

import os, sys, asyncio, statistics, time, argparse
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "ai-layer"))
parser = argparse.ArgumentParser()
parser.add_argument("--model", choices=["base","small","tiny.en","base.en"], default="tiny.en")
parser.add_argument("--runs", type=int, default=3)
args = parser.parse_args()
os.environ.update(
    STT_PROVIDER="faster_whisper",
    TTS_PROVIDER="piper",
    RELAY_ENGLISH_MODEL=args.model,
    GEMINI_FALLBACK_ENABLED="false",
)
from local_speech import Router


async def run():
    r = Router()
    samples = []
    try:
        await r.startup()
        print(r.status())
        data = (root / "frontend/public/test-speech.wav").read_bytes()
        for _ in range(max(1, args.runs)):
            t = time.perf_counter()
            answer = await r.recognize(data, "audio/wav")
            t2 = time.perf_counter()
            stream = r.speak("A microphone converts sound into an electrical signal.")
            audio, rate = await anext(stream)
            t3 = time.perf_counter()
            await stream.aclose()
            assert answer and audio
            samples.append(((t2 - t) * 1000, (t3 - t2) * 1000))
            print(answer, rate, "Hz")
        for label, values in zip(("STT", "Piper first chunk"), zip(*samples)):
            print(
                label,
                "median ms",
                round(statistics.median(values)),
                "max ms",
                round(max(values)),
            )
    finally:
        r.close()


asyncio.run(run())
