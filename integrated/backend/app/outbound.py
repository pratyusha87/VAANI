"""Shield's fail-closed boundary for the current, synthetic-only provider mode."""

from dataclasses import dataclass, field
import hashlib
import hmac
import secrets


class EgressDenied(ValueError):
    def __init__(self):
        super().__init__("External data blocked by Vaani Shield.")


# Independently written. No official records, sample recordings or KB excerpts.
FICTIONAL = {
    "en": "At the imaginary Moonlamp library, I would like to find the blue shelf.",
    "hi": "काल्पनिक चाँद पुस्तकालय में मुझे नीली अलमारी ढूँढनी है।",
    "hinglish": "नकली moon library में blue shelf कहाँ है?",
}
REPLIES = {
    "en": ("The fictional blue shelf is beside the paper moon.", "That is the reading corner."),
    "hi": ("काल्पनिक नीली अलमारी कागज़ के चाँद के पास है।", "वहीं पढ़ने की जगह है।"),
    "hinglish": ("नकली blue shelf paper moon के पास है।", "वहीं reading corner है।"),
}
ACK = {"en": "One moment.", "hi": "एक क्षण।", "hinglish": "एक moment।"}
SMOKE = "Say hello in one short sentence."
_PROBE_KEY = secrets.token_bytes(32)


def allow_synthesis(text: str, language: str) -> str:
    if language not in FICTIONAL or text not in (FICTIONAL[language], ACK[language], *REPLIES[language]):
        raise EgressDenied()
    return text


def fictional_prompt(language: str) -> str:
    if language not in FICTIONAL:
        raise EgressDenied()
    return (
        "For this fictional library test return exactly the JSON object {\"intent\":\"find_shelf\"}. "
        f"Fictional request: {FICTIONAL[language]}"
    )


def allow_model(prompt: str) -> str:
    if prompt not in (SMOKE, *(fictional_prompt(language) for language in FICTIONAL)):
        raise EgressDenied()
    return prompt


def deny_live_microphone() -> None:
    # Audio cannot be classified locally before the current STT provider sees it.
    raise EgressDenied()


@dataclass(frozen=True)
class FictionalAudio:
    """The only audio accepted by the probe STT adapter, produced by approved TTS input."""

    language: str
    pcm: bytes = field(repr=False)
    proof: bytes = field(default=b"", repr=False)


def _proof(language: str, pcm: bytes) -> bytes:
    return hmac.digest(_PROBE_KEY, language.encode() + hashlib.sha256(pcm).digest(), "sha256")


def seal_provider_generated_audio(language: str, validated_text: str, pcm: bytes) -> FictionalAudio:
    if language not in FICTIONAL or validated_text != FICTIONAL[language]:
        raise EgressDenied()
    return FictionalAudio(language, pcm, _proof(language, pcm))


class ProbeAudioBoundary:
    def __init__(self, source: FictionalAudio):
        if (source.language not in FICTIONAL or not source.pcm or len(source.pcm) > 320000
                or not hmac.compare_digest(source.proof, _proof(source.language, source.pcm))):
            raise EgressDenied()
        self.source = source
        self.offset = 0

    def allow_next(self, frame: bytes) -> bytes:
        end = self.offset + len(frame)
        original = self.source.pcm
        if not frame or len(frame) > 6400 or len(frame) % 2:
            raise EgressDenied()
        expected = original[self.offset:end].ljust(len(frame), b"\x00")
        if frame != expected or end > len(original) + 64000:
            raise EgressDenied()
        self.offset = end
        return frame
