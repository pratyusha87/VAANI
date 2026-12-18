"""Loopback-only speech recognition using an already installed model."""

from pathlib import Path
from threading import Lock
from time import perf_counter

from fastapi import HTTPException

from .config import local_configuration
from . import intent_terms as terms

RATE = 16000
MAX_SECONDS = 10
MAX_BYTES = RATE * 2 * MAX_SECONDS
CUE_DIR = Path(".vaani/voice-cues")
CUE_TEXT = {"en": "Please check the screen.", "hi": "कृपया स्क्रीन देखें।"}
INDIC_MODEL = Path(".vaani/asr-models/indicconformer")
LANGUAGE_MODELS = {
    "hi": Path(".vaani/asr-models/hi"),
    "hinglish": Path(".vaani/asr-models/hinglish"),
}


def _unclear_card(words: tuple[str, ...]) -> bool:
    # Never re-decode a known product, a qualification, or a competing request.
    if not 4 <= len(words) <= 6 or words[0] != "block" or words[-1] != "card":
        return False
    protected = terms.CANCEL + terms.NEGATION + terms.TEMPORARY + terms.PERMANENT + terms.CONTROL
    if terms.match(words[1:], protected) or any(terms.match(words, v) for v in terms.WORKFLOWS.values()):
        return False
    return not any(word in {"credit", "debit", "another", "their", "his", "her", "your", "and", "or",
                            "prepaid", "gift", "travel", "business", "forex", "lost", "stolen", "atm",
                            "otp", "pin", "cvv", "password"}
                   or any(ch.isdigit() for ch in word) for word in words)


def _english_card_retry(model, samples, transcript: str) -> str:
    if not _unclear_card(terms.tokens(transcript.casefold())):
        return transcript
    segments, _ = model.transcribe(
        samples, language="en", beam_size=1, vad_filter=True, condition_on_previous_text=False,
        hotwords="My debit card. My credit card. My account.",
    )
    candidate = " ".join(segment.text.strip() for segment in segments).strip()
    # Accept only a duration question. A retry cannot supply a duration,
    # channel, confirmation, or even an account read.
    if candidate.casefold().strip(" .?!") == "block my debit card":
        return candidate
    return transcript


def whisper_files_ready(path: Path) -> bool:
    # A missing tokenizer would let faster-whisper use its remote fallback.
    return all((path / name).is_file() for name in ("model.bin", "config.json", "tokenizer.json")) and any(
        (path / name).is_file() for name in ("vocabulary.txt", "vocabulary.json")
    )


def cached_whisper_path(size: str) -> Path | None:
    from huggingface_hub import try_to_load_from_cache

    cached = try_to_load_from_cache(f"Systran/faster-whisper-{size}", "model.bin")
    if isinstance(cached, str):
        path = Path(cached).parent
        if whisper_files_ready(path):
            return path
    return None


def english_whisper_path(mode: str) -> Path:
    """Prefer measured English Base; retain the previous Tiny baseline."""
    if mode not in {"auto", "base", "tiny"}:
        raise ValueError("Unknown English STT configuration")
    for size in ("base", "tiny") if mode == "auto" else (mode,):
        path = cached_whisper_path(size)
        if path is not None:
            return path
    raise FileNotFoundError("Offline English speech model unavailable")


class IndicConformer:
    def __init__(self):
        import sherpa_onnx

        self.recognizer = sherpa_onnx.OfflineRecognizer.from_nemo_ctc(
            model=str(INDIC_MODEL / "model.int8-matmul.onnx"), tokens=str(INDIC_MODEL / "tokens.txt"),
            sample_rate=RATE, num_threads=4, provider="cpu",
        )

    def decode(self, samples) -> str:
        stream = self.recognizer.create_stream()
        stream.accept_waveform(RATE, samples)
        self.recognizer.decode_stream(stream)
        return stream.result.text.strip()


class LocalRecognizer:
    def __init__(self):
        self.lock = Lock()
        self.models = {}
        settings = local_configuration()
        self.backend = {
            "en": (settings.get("VAANI_ENGLISH_STT") or "auto").strip(),
            "hi": (settings.get("VAANI_HINDI_STT") or "auto").strip(),
            "hinglish": (settings.get("VAANI_HINGLISH_STT") or "auto").strip(),
        }
        self.indic = None

    def transcribe(self, pcm: bytes, language: str) -> tuple[str, float]:
        if not pcm or len(pcm) > MAX_BYTES or len(pcm) % 2:
            raise HTTPException(422, "Expected bounded 16 kHz mono PCM audio")
        if not self.lock.acquire(blocking=False):
            raise HTTPException(429, "Local speech is busy. Try again.")
        try:
            started = perf_counter()
            import numpy as np
            samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
            mode = self.backend.get(language, "tiny")
            allowed = {"auto", "base", "tiny"} if language == "en" else {"tiny", "whisper", "indicconformer", "auto"}
            if mode not in allowed:
                raise ValueError("Unknown local STT configuration")
            if mode == "indicconformer" or (mode == "auto" and language == "hi" and (INDIC_MODEL / "model.int8-matmul.onnx").is_file()):
                if self.indic is None:
                    if not all((INDIC_MODEL / item).is_file() for item in ("model.int8-matmul.onnx", "tokens.txt")):
                        raise FileNotFoundError("Offline IndicConformer files unavailable")
                    self.indic = IndicConformer()
                transcript = self.indic.decode(samples)
            else:
                if language == "en":
                    path = english_whisper_path(mode)
                else:
                    candidate = LANGUAGE_MODELS.get(language) if mode != "tiny" else None
                    if candidate is not None and whisper_files_ready(candidate):
                        path = candidate
                    elif mode == "whisper":
                        raise FileNotFoundError("Language-specific Whisper cache unavailable")
                    else:
                        path = cached_whisper_path("tiny")
                        if path is None:
                            raise FileNotFoundError("Offline speech model unavailable")
                if path not in self.models:
                    from faster_whisper import WhisperModel

                    self.models[path] = WhisperModel(str(path), device="cpu", compute_type="int8",
                                                     cpu_threads=4, local_files_only=True)
                segments, _ = self.models[path].transcribe(
                    samples, language={"en": "en", "hi": "hi", "hinglish": "hi"}[language],
                    beam_size=1, vad_filter=True, condition_on_previous_text=False,
                )
                transcript = " ".join(segment.text.strip() for segment in segments).strip()
                if language == "en":
                    transcript = _english_card_retry(self.models[path], samples, transcript)
        except Exception:
            raise HTTPException(503, "Local recognition is unavailable. Text banking is ready.") from None
        finally:
            self.lock.release()
        if len(transcript) > 500:
            raise HTTPException(422, "Try a shorter phrase")
        return transcript, (perf_counter() - started) * 1000
