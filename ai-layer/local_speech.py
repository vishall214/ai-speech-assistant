"""Local models. One bounded worker per model, shared across connections."""

import asyncio, os, io, logging, time, threading
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from settings import root
from contextvars import ContextVar

log = logging.getLogger("uvicorn.error")


class Busy(RuntimeError):
    pass


class Unavailable(RuntimeError):
    pass


def enabled(name, default="false"):
    return os.getenv(name, default).lower() in ("true", "1", "yes")


class Worker:
    def __init__(self, name):
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix=name)
        self.slots = threading.BoundedSemaphore(2)

    async def run(self, fn, *args):
        if not self.slots.acquire(False):
            raise Busy("Speech worker busy")
        try:
            future = self.pool.submit(fn, *args)
        except BaseException:
            self.slots.release()
            raise
        future.add_done_callback(lambda _: self.slots.release())
        return await asyncio.wrap_future(future)


class Router:
    def __init__(self):
        self.stt = os.getenv("STT_PROVIDER") or "faster_whisper"
        self.tts = os.getenv("TTS_PROVIDER") or "piper"
        if self.stt not in ("faster_whisper", "gemini") or self.tts not in (
            "piper",
            "gemini",
        ):
            raise ValueError("Check STT_PROVIDER and TTS_PROVIDER")
        self.fallback = enabled("GEMINI_FALLBACK_ENABLED") and bool(os.getenv("GEMINI_API_KEY","").strip())
        self.name = os.getenv("RELAY_ENGLISH_MODEL") or "tiny.en"
        if self.name not in ("tiny.en","base.en","base","small"):
            raise ValueError("Invalid RELAY_ENGLISH_MODEL")
        self.language = "en"
        self.whisper = self.voice = None
        self.stt_error = None
        self.tts_error = None
        self.recorder, self.speaker = Worker("whisper"), Worker("piper")
        self.until = {}
        self.last_stt = ContextVar("turn_stt", default="none")
        self.last_tts = ContextVar("turn_tts", default="none")

    def load_stt(self):
        from faster_whisper import WhisperModel
        import numpy as np

        path = root / "models" / "whisper" / self.name
        if not (path / "tokenizer.json").is_file():
            raise FileNotFoundError(path)
        model = WhisperModel(
            str(path),
            device=os.getenv("WHISPER_DEVICE", "cpu"),
            compute_type=os.getenv("WHISPER_COMPUTE_TYPE", "int8"),
            cpu_threads=int(os.getenv("WHISPER_CPU_THREADS", "4")),
            num_workers=1,
            local_files_only=True,
        )
        if enabled("MODEL_WARMUP", "true"):
            list(
                model.transcribe(
                    np.zeros(16000, dtype=np.float32), language="en", beam_size=1
                )[0]
            )
        self.whisper = model

    def load_tts(self):
        from piper_tts import PiperVoice, SynthesisConfig

        voice = os.getenv("PIPER_VOICE") or "en_US-lessac-medium"
        if not voice.startswith("en_"):
            raise ValueError("Choose an English Piper voice")
        path = root / (os.getenv("PIPER_MODEL_PATH") or f"models/piper/{voice}.onnx")
        config = root / (os.getenv("PIPER_CONFIG_PATH") or str(path) + ".json")
        self.synth = SynthesisConfig(
            length_scale=float(os.getenv("PIPER_LENGTH_SCALE", "1")),
            volume=float(os.getenv("PIPER_VOLUME", "1")),
        )
        model = PiperVoice.load(path, config_path=config)
        if enabled("MODEL_WARMUP", "true"):
            list(model.synthesize("Ready.", syn_config=self.synth))
        self.voice = model

    async def startup(self):
        if "gemini" in (self.stt, self.tts) and not os.getenv("GEMINI_API_KEY"):
            raise ValueError("Selected Gemini requires GEMINI_API_KEY")
        for name, needed, worker, load in [
            ("STT", self.stt != "gemini", self.recorder, self.load_stt),
            ("TTS", self.tts != "gemini", self.speaker, self.load_tts),
        ]:
            if needed:
                try:
                    await worker.run(load)
                except Exception as exc:
                    reason = f"{type(exc).__name__}: {str(exc)[:300]}"
                    if name == "STT":
                        self.stt_error = reason
                    else:
                        self.tts_error = reason
                    log.warning(
                        "%s not ready: %s",
                        name,
                        reason,
                    )

    def close(self):
        for worker in (self.recorder, self.speaker):
            worker.pool.shutdown(wait=True, cancel_futures=True)

    def status(self):
        return dict(
            stt=self.stt,
            tts=self.tts,
            model=self.name,
            language=self.language,
            whisper_ready=self.whisper is not None,
            piper_ready=self.voice is not None,
            gemini_fallback=self.fallback and bool(os.getenv("GEMINI_API_KEY")),
            stt_error=self.stt_error,
            tts_error=self.tts_error,
        )

    def cloud(self, stage):
        if time.monotonic() < self.until.get(stage, 0):
            raise Busy("Cloud cooldown")
        return import_module(stage)

    def cool(self, stage, exc):
        if (
            str(getattr(exc, "status_code", None) or getattr(exc, "code", None))
            == "429"
        ):
            self.until[stage] = time.monotonic() + 60

    def decode(self, data, mime):
        import numpy as np
        from faster_whisper.audio import decode_audio

        if not data or mime not in ("audio/wav", "audio/webm") or len(data) > 8388608:
            return None
        try:
            x = decode_audio(io.BytesIO(data), sampling_rate=16000)
        except Exception:
            return None
        if not 1600 <= x.size <= 16000 * 62 or not np.isfinite(x).all():
            return None
        frames = x[: x.size // 320 * 320].reshape(-1, 320)
        if (np.mean(frames**2, axis=1) > 1e-6).sum() < 4:
            return None
        return x

    def infer(self, x):
        if self.whisper is None:
            raise Unavailable(self.stt_error or "Whisper unavailable")
        try:
            segments, _ = self.whisper.transcribe(
                x,
                language="en", task="transcribe",
                beam_size=int(os.getenv("WHISPER_BEAM_SIZE", "1")),
                temperature=0,
                condition_on_previous_text=False,
                vad_filter=False,
            )
            return "".join(s.text for s in segments).strip()
        except Exception as exc:
            log.warning(
                "STT transcription failed: %s: %s",
                type(exc).__name__,
                str(exc)[:300],
            )
            raise Unavailable("Local Whisper transcription failed") from exc

    async def recognize(self, data, mime):
        x = await self.recorder.run(self.decode, data, mime)
        if x is None:
            return ""
        if self.stt != "gemini":
            try:
                self.last_stt.set(self.stt)
                return await self.recorder.run(self.infer, x)
            except Busy:
                raise
            except (Unavailable, RuntimeError, OSError):
                if not self.fallback:
                    raise
        await asyncio.sleep(0)
        self.last_stt.set("gemini")
        try:
            return await self.cloud("stt").recognize(data, mime)
        except Exception as exc:
            self.cool("stt", exc)
            raise

    def chunks(self, text):
        if self.voice is None:
            raise Unavailable("Piper unavailable")
        for c in self.voice.synthesize(text, syn_config=self.synth):
            if c.sample_width != 2 or c.sample_channels != 1:
                raise Unavailable("Need mono PCM16")
            if c.audio_int16_bytes:
                yield (c.audio_int16_bytes, c.sample_rate)

    async def speak(self, text):
        if not text.strip():
            return
        sent = False
        if self.tts != "gemini":
            self.last_tts.set("piper")
            it = self.chunks(text)
            try:
                while True:
                    item = await self.speaker.run(next, it, None)
                    if item is None:
                        break
                    sent = True
                    yield item
                if sent:
                    return
                raise Unavailable("No audio")
            except Busy:
                raise
            except (Unavailable, RuntimeError, OSError):
                if sent or not self.fallback:
                    raise
        await asyncio.sleep(0)
        self.last_tts.set("gemini")
        try:
            async for audio in self.cloud("tts").stream_speech(text):
                yield audio, 24000
        except Exception as exc:
            self.cool("tts", exc)
            raise
