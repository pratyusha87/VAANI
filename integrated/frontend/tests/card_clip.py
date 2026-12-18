"""TEST_ONLY. Two independently authored utterances for the local browser microphone."""

import wave

from piper_tts import PiperVoice

from backend.app.local_synthesis import MODELS, VOICES, render
from backend.local_voice_benchmark import resample


if __name__ == "__main__":
    # Keep the synthetic caller at normal speed when tuning the assistant.
    voice = PiperVoice.load(MODELS / VOICES["en"])
    with wave.open(".vaani/v2-card-fixture.wav", "wb") as clip:
        clip.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        clip.writeframes(bytes(16000))
        for phrase in ("Block my debit card.", "Temporarily."):
            clip.writeframes(resample(render(voice, phrase)[0]))
            clip.writeframes(bytes(32000 * 9))
