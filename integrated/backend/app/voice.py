from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager
from typing import Literal, Protocol

from pydantic import BaseModel


class VoiceEvent(BaseModel):
    type: Literal["caption", "audio", "status", "interrupt", "confirmation", "endpoint", "timing", "turn_end"]
    text: str | None = None
    pcm16_base64: str | None = None
    sample_rate: int | None = None
    confirmation_id: str | None = None
    metrics_ms: dict[str, float] | None = None


def speech_payload(answer: str, *, local_display_only: bool, language: str) -> str:
    if not local_display_only:
        return answer
    return {
        "en": "Please review the details on your screen.",
        "hi": "कृपया स्क्रीन पर विवरण देखें।",
        "hinglish": "कृपया screen पर details देखें।",
    }[language]


class VoiceStream(Protocol):
    async def send_pcm16(self, frame: bytes) -> None: ...

    async def interrupt(self) -> None: ...

    def events(self) -> AsyncIterator[VoiceEvent]: ...


class VoiceProvider(Protocol):
    def open(
        self, language: str, sample_rate: int,
    ) -> AbstractAsyncContextManager[VoiceStream]: ...


class SpeechToText(Protocol):
    def open(self, language: str, sample_rate: int) -> AbstractAsyncContextManager[VoiceStream]: ...


class IntentModel(Protocol):
    async def propose(self, *, text: str, language: str) -> str: ...


class TextToSpeech(Protocol):
    def synthesize(self, *, validated_text: str, language: str) -> AsyncIterator[VoiceEvent]: ...
