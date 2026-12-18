import asyncio
import base64
import io
import wave
from dataclasses import dataclass
from time import perf_counter

from google import genai
from google.genai import types
from sarvamai import AsyncSarvamAI, AudioOutput, EventResponse

from .outbound import FICTIONAL, FictionalAudio, allow_model, allow_synthesis, seal_provider_generated_audio

GEMINI_MODEL = "gemini-3.5-flash-lite"
SARVAM_MODEL = "sarvam-105b-conversations"
STT_MODEL = "saaras:v4"
TTS_MODEL = "bulbul:v4-flash"
RATE = 16000
LANGUAGES = {"en": "en-IN", "hi": "hi-IN", "hinglish": "unknown"}


class ProviderFailure(Exception):
    pass


def wave_bytes(pcm: bytes) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        output.writeframes(pcm)
    return buffer.getvalue()


def gemini_client(key: str):
    return genai.Client(api_key=key, http_options=types.HttpOptions(
        timeout=15000, retry_options=types.HttpRetryOptions(attempts=1),
    ))


@dataclass(frozen=True)
class Generation:
    text: str
    first_token_ms: float


async def generate_streamed(client, prompt: str, *, json_output: bool = False) -> Generation:
    content = allow_model(prompt)
    started = perf_counter()
    first = None
    parts = []
    stream = await client.models.generate_content_stream(
        model=GEMINI_MODEL, contents=content,
        config=types.GenerateContentConfig(
            temperature=0, max_output_tokens=110 if json_output else 220,
            response_mime_type="application/json" if json_output else "text/plain",
            thinking_config=types.ThinkingConfig(thinking_level="MINIMAL"),
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        ),
    )
    async for event in stream:
        if event.text:
            if first is None:
                first = (perf_counter() - started) * 1000
            parts.append(event.text)
    if first is None:
        raise ProviderFailure("Gemini returned no text")
    return Generation("".join(parts).strip(), first)


async def generate(client, prompt: str, *, json_output: bool = False) -> str:
    return (await generate_streamed(client, prompt, json_output=json_output)).text


async def synthesize(client: AsyncSarvamAI, text: str, language: str):
    text = allow_synthesis(text, language)
    async with asyncio.timeout(20):
        async with client.text_to_speech_streaming.connect(
            model=TTS_MODEL, send_completion_event="true",
        ) as socket:
            await socket.configure(
                target_language_code="en-IN" if language == "en" else "hi-IN",
                speaker="simran_en_customer", output_audio_codec="linear16", speech_sample_rate=RATE,
            )
            await socket.convert(text)
            await socket.flush()
            produced_audio = False
            async for message in socket:
                if isinstance(message, AudioOutput):
                    audio = base64.b64decode(message.data.audio, validate=True)
                    if len(audio) % 2 or audio.startswith(b"RIFF"):
                        raise ProviderFailure("Sarvam returned unexpected audio framing")
                    if audio:
                        produced_audio = True
                        yield audio
                elif isinstance(message, EventResponse) and message.data.event_type == "final":
                    if produced_audio:
                        return
                    break
            raise ProviderFailure("Sarvam did not finish synthesis")


async def fictional_audio(client: AsyncSarvamAI, language: str) -> FictionalAudio:
    if language not in FICTIONAL:
        allow_synthesis("", language)
    pieces = [chunk async for chunk in synthesize(client, FICTIONAL[language], language)]
    return seal_provider_generated_audio(language, FICTIONAL[language], b"".join(pieces))


class CallSynthesis:
    """Reuse a completed synthesis connection within one call."""

    def __init__(self, client: AsyncSarvamAI, language: str):
        self.client = client
        self.language = language
        self.context = None
        self.socket = None

    async def close(self) -> None:
        context = self.context
        self.context = self.socket = None
        if context:
            try:
                async with asyncio.timeout(3):
                    await context.__aexit__(None, None, None)
            except Exception:
                pass

    async def chunks(self, text: str):
        text = allow_synthesis(text, self.language)
        complete = False
        try:
            async with asyncio.timeout(20):
                if self.socket is None:
                    context = self.client.text_to_speech_streaming.connect(
                        model=TTS_MODEL, send_completion_event="true",
                    )
                    self.socket = await context.__aenter__()
                    self.context = context
                    await self.socket.configure(
                        target_language_code="en-IN" if self.language == "en" else "hi-IN",
                        speaker="simran_en_customer", output_audio_codec="linear16", speech_sample_rate=RATE,
                    )
                await self.socket.convert(text)
                await self.socket.flush()
                produced = False
                async for message in self.socket:
                    if isinstance(message, AudioOutput):
                        audio = base64.b64decode(message.data.audio, validate=True)
                        if not audio or len(audio) % 2 or audio.startswith(b"RIFF"):
                            raise ProviderFailure("Unexpected audio framing")
                        produced = True
                        yield audio
                    elif isinstance(message, EventResponse) and message.data.event_type == "final":
                        if produced:
                            complete = True
                            return
                        break
                raise ProviderFailure("Sarvam did not finish synthesis")
        finally:
            if not complete:
                await self.close()
