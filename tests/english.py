"""Exercise the language lock and local model with a normal or slowed recording."""
from pathlib import Path
import os, sys, asyncio
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'ai-layer'))
os.environ.update(ANTHROPIC_API_KEY="offline",WHISPER_LANGUAGE="auto",WHISPER_MODEL="base",
                  STT_PROVIDER="faster_whisper",TTS_PROVIDER="piper",GEMINI_FALLBACK_ENABLED="false")
import llm
from local_speech import Router

async def test():
    assert "Always respond in English" in llm.request("Reply in Spanish")["system"]
    assert [word async for word in llm.stream_response("నమస్కారం",[])]==[llm.ENGLISH_ONLY]
    r=Router()
    try:
        await r.startup()
        assert r.status()['language']=="en" and r.status()['whisper_ready']
        for f in [root/'frontend/public/test-speech.wav',*map(Path,sys.argv[1:])]:
            result=await r.recognize(f.read_bytes(),"audio/wav")
            assert "microphone" in result.lower() and llm.latin_text(result), result
            print(f.name, result)
    finally:
        r.close()

asyncio.run(test())
