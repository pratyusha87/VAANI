from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.app import local_speech


def test_english_model_auto_prefers_base_and_falls_back_to_cached_tiny(monkeypatch):
    available = {"base": Path("base-cache"), "tiny": Path("tiny-cache")}
    monkeypatch.setattr(local_speech, "cached_whisper_path", available.get)

    assert local_speech.english_whisper_path("auto") == available["base"]
    assert local_speech.english_whisper_path("tiny") == available["tiny"]
    assert local_speech.english_whisper_path("base") == available["base"]
    available.pop("base")
    assert local_speech.english_whisper_path("auto") == available["tiny"]
    with pytest.raises(FileNotFoundError):
        local_speech.english_whisper_path("base")
    available.clear()
    with pytest.raises(FileNotFoundError):
        local_speech.english_whisper_path("auto")
    with pytest.raises(ValueError):
        local_speech.english_whisper_path("unknown-model")


def test_incomplete_whisper_cache_is_rejected_without_remote_tokenizer(monkeypatch, tmp_path):
    import huggingface_hub

    for name in ("model.bin", "config.json", "vocabulary.txt"):
        (tmp_path / name).touch()
    monkeypatch.setattr(huggingface_hub, "try_to_load_from_cache", lambda *_: str(tmp_path / "model.bin"))
    assert local_speech.cached_whisper_path("base") is None
    (tmp_path / "tokenizer.json").touch()
    assert local_speech.cached_whisper_path("base") == tmp_path


def test_english_recognizer_reuses_cached_base_on_cpu(monkeypatch):
    import faster_whisper

    loads = []
    calls = []

    class FakeWhisper:
        def __init__(self, path, **options):
            loads.append((path, options))

        def transcribe(self, samples, **options):
            calls.append(options)
            return [SimpleNamespace(text="Debit card.")], None

    monkeypatch.setattr(faster_whisper, "WhisperModel", FakeWhisper)
    monkeypatch.setattr(local_speech, "local_configuration", lambda: {})
    monkeypatch.setattr(local_speech, "cached_whisper_path", lambda size: Path(f"{size}-cache"))
    recognizer = local_speech.LocalRecognizer()

    for _ in range(2):
        transcript, elapsed = recognizer.transcribe(b"\x00\x01" * 320, "en")
        assert transcript == "Debit card." and elapsed >= 0
    assert loads == [("base-cache", {
        "device": "cpu", "compute_type": "int8", "cpu_threads": 4, "local_files_only": True,
    })]
    assert calls == [{
        "language": "en", "beam_size": 1, "vad_filter": True, "condition_on_previous_text": False,
    }] * 2


@pytest.mark.parametrize("installed", [True, False])
def test_startup_warms_silence_only_and_keeps_text_available(monkeypatch, installed):
    from fastapi import HTTPException
    from fastapi.testclient import TestClient
    from backend.app.main import app

    calls = []

    def warm(pcm, language):
        calls.append((pcm, language))
        if not installed:
            raise HTTPException(503, "Missing optional test model")
        return (b"RIFF_TEST_ONLY", 0, 0) if isinstance(pcm, str) else ("", 0)

    monkeypatch.setattr(app.state.local_recognizer, "transcribe", warm)
    monkeypatch.setattr(app.state.local_synthesis, "speak", warm)
    monkeypatch.setattr(app.state, "screen_cues", {}, raising=False)
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        if installed:
            for language in ("en", "hi", "hinglish"):
                assert client.get(f"/api/speech/screen-cue/{language}").content == b"RIFF_TEST_ONLY"
    assert calls == [(bytes(32000), "en"), (local_speech.CUE_TEXT["en"], "en"), (local_speech.CUE_TEXT["hi"], "hi")]


@pytest.mark.parametrize("candidate", [
    "Block my debit card.", "Permanently block my debit card.", "Disable ECOM on my debit card.",
    "My balance", "yes", "temporary", "",
])
def test_retry_can_only_recover_a_duration_question(candidate):
    from backend.app.dialogue import Intent, clear_intent

    original = "Block by dead at card."
    model = SimpleNamespace(transcribe=lambda *a, **kw: ([SimpleNamespace(text=candidate)], None))
    result = local_speech._english_card_retry(model, None, original)
    assert result == (candidate if candidate == "Block my debit card." else original)
    proposal = clear_intent(result)
    assert proposal.intent in (Intent.DEBIT_CARD_CLARIFY, Intent.DEBIT_BLOCK_CHOICE)
    assert not proposal.action


@pytest.mark.parametrize("original", [
    "Block my credit card", "Block my debit card", "Don't block my card", "Block my card permanently",
    "Block no card", "Block my temporary card", "Block her card", "Block my ATM card", "My balance",
    "Block my gift card", "Block my card", "Block my business card",
])
def test_known_negated_qualified_or_unrelated_words_never_retry(original):
    assert local_speech._english_card_retry(None, None, original) == original


@pytest.mark.parametrize("language", ["en", "hi", "hinglish"])
def test_local_replies_use_language_pace_and_pause_only_between_sentences(language):
    from io import BytesIO
    import wave
    from backend.app.local_synthesis import LocalSynthesis

    settings = []
    chunk = SimpleNamespace(sample_rate=16000, sample_channels=1, sample_width=2,
                            audio_int16_bytes=b"\x01\x02" * 10)

    def synthesize(text, **kwargs):
        settings.append(kwargs)
        yield chunk
        yield chunk

    engine = LocalSynthesis()
    engine.voices["en" if language == "en" else "hi"] = SimpleNamespace(synthesize=synthesize)
    wav, _, _ = engine.speak("One. Two.", language)
    with wave.open(BytesIO(wav)) as audio:
        data = audio.readframes(audio.getnframes())
        assert audio.getframerate() == 16000
    assert settings[0]["syn_config"].length_scale == (1.35 if language == "en" else 1.22)
    assert data == chunk.audio_int16_bytes + bytes(8000) + chunk.audio_int16_bytes
