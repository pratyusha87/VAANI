"""In-memory, CPU-only synthesis. The caller supplies trusted narration."""
from io import BytesIO
from pathlib import Path
from threading import Lock
from time import perf_counter
import wave

from fastapi import HTTPException

MODELS = Path(".vaani/piper")
VOICES = {"en": "en_US-lessac-medium.onnx", "hi": "hi_IN-priyamvada-medium.onnx"}
LENGTH_SCALE = {"en": 1.35, "hi": 1.22, "hinglish": 1.22}
SENTENCE_PAUSE_MS = 250


def render(voice, text: str, *, reply_language: str | None = None):
    started = perf_counter()
    output = BytesIO()
    first_ms = None
    options = {}
    if reply_language is not None:
        from piper_tts import SynthesisConfig

        options["syn_config"] = SynthesisConfig(length_scale=LENGTH_SCALE[reply_language])
    with wave.open(output, "wb") as writer:
        for chunk in voice.synthesize(text, **options):
            if first_ms is None:
                first_ms = (perf_counter() - started) * 1000
                writer.setparams((chunk.sample_channels, chunk.sample_width, chunk.sample_rate, 0, "NONE", "not compressed"))
            elif reply_language is not None:
                # Piper yields a chunk per sentence. Keep the measured first
                # audio time and insert silence only between complete sentences.
                frames = chunk.sample_rate * SENTENCE_PAUSE_MS // 1000
                writer.writeframes(bytes(frames * chunk.sample_width * chunk.sample_channels))
            writer.writeframes(chunk.audio_int16_bytes)
    if first_ms is None:
        raise RuntimeError("Piper returned no audio")
    return output.getvalue(), first_ms, (perf_counter() - started) * 1000



class LocalSynthesis:
    def __init__(self):
        self.lock = Lock()
        self.voices = {}

    def speak(self, text: str, language: str) -> tuple[bytes, float, float]:
        if not self.lock.acquire(blocking=False):
            raise HTTPException(429, "Local synthesis is busy")
        try:
            from piper_tts import PiperVoice

            voice_id = "en" if language == "en" else "hi"
            if voice_id not in self.voices:
                self.voices[voice_id] = PiperVoice.load(MODELS / VOICES[voice_id])
            return render(self.voices[voice_id], text, reply_language=language)
        except Exception:
            raise HTTPException(503, "Local speech playback is unavailable") from None
        finally:
            self.lock.release()
