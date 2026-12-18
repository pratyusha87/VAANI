"""Provider-only latency probe. No app, files, microphone or official banking inputs."""

import argparse
import asyncio
import base64
import json
from contextlib import aclosing
from math import ceil
from statistics import median
from time import perf_counter

from sarvamai import AsyncSarvamAI

from .app.config import Settings
from .app.outbound import ACK, FICTIONAL, REPLIES, ProbeAudioBoundary, fictional_prompt
from .app.providers import (
    LANGUAGES, RATE, STT_MODEL, CallSynthesis, fictional_audio, gemini_client, generate_streamed,
    synthesize, wave_bytes,
)


async def recognition(socket, source):
    gate = ProbeAudioBoundary(source)
    speech_end = asyncio.Event()
    clocks = {}

    async def send():
        for i in range(0, len(source.pcm), 3200):
            frame = gate.allow_next(source.pcm[i:i + 3200])
            await socket.transcribe(audio=base64.b64encode(wave_bytes(frame)).decode(), sample_rate=RATE)
            await asyncio.sleep(len(frame) / (RATE * 2))
        clocks["audio_end"] = perf_counter()
        speech_end.set()
        for _ in range(6):
            frame = gate.allow_next(bytes(3200))
            await socket.transcribe(audio=base64.b64encode(wave_bytes(frame)).decode(), sample_rate=RATE)
            await asyncio.sleep(.1)
        await socket.flush()

    task = asyncio.create_task(send())
    try:
        async with asyncio.timeout(12):
            async for event in socket:
                data = getattr(event, "data", None)
                signal = getattr(data, "signal_type", None)
                if signal == "END_SPEECH":
                    clocks["endpoint"] = perf_counter()
                if getattr(event, "type", None) == "error":
                    raise RuntimeError("Speech recognition rejected the fixture")
                if getattr(data, "transcript", None):
                    clocks["final"] = perf_counter()
                    await speech_end.wait()
                    return clocks
        raise RuntimeError("Speech recognition did not finish")
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def elapsed(start, end):
    return round((end - start) * 1000)


async def run(repetitions, measure_ack):
    settings = Settings.from_environment()
    if not (settings.gemini_api_key and settings.sarvam_api_key):
        raise SystemExit("Provider credentials are unavailable")
    sarvam = AsyncSarvamAI(api_subscription_key=settings.sarvam_api_key, timeout=15)
    async with gemini_client(settings.gemini_api_key).aio as gemini:
        for language in FICTIONAL:
            samples = []
            failures = 0
            try:
                source = await fictional_audio(sarvam, language)
                if measure_ack:
                    start = perf_counter()
                    async with aclosing(synthesize(sarvam, ACK[language], language)) as chunks:
                        async for _ in chunks:
                            print(json.dumps({"language": language, "ack_first_audio_ms": elapsed(start, perf_counter())}), flush=True)
                            break
                async with sarvam.speech_to_text_streaming.connect(
                    model=STT_MODEL, language_code=LANGUAGES[language], sample_rate=str(RATE),
                    mode="codemix" if language == "hinglish" else "transcribe",
                    vad_signals="true", flush_signal="true", negative_frames_count="10",
                ) as stt:
                    for turn in range(repetitions):
                        output = CallSynthesis(sarvam, language)
                        try:
                            clocks = await recognition(stt, source)
                            model_start = perf_counter()
                            generated = await generate_streamed(gemini, fictional_prompt(language), json_output=True)
                            validation = perf_counter()
                            if json.loads(generated.text) != {"intent": "find_shelf"}:
                                raise RuntimeError("Unexpected classification")
                            tts_start = perf_counter()
                            first = None
                            for sentence in REPLIES[language]:
                                async for _ in output.chunks(sentence):
                                    if first is None:
                                        first = perf_counter()
                            if first is None:
                                raise RuntimeError("No synthesis audio")
                            result = {
                                "session": "first_turn" if turn == 0 else "warm_stt",
                                "endpoint_ms": elapsed(clocks["audio_end"], clocks["endpoint"]) if "endpoint" in clocks else None,
                                "stt_final_ms": elapsed(clocks["endpoint"], clocks["final"]) if "endpoint" in clocks else None,
                                "llm_first_token_ms": round(generated.first_token_ms),
                                "llm_total_ms": elapsed(model_start, validation),
                                "validation_ms": elapsed(validation, tts_start),
                                "tts_first_audio_ms": elapsed(tts_start, first),
                                "substantive_first_audio_ms": elapsed(clocks["audio_end"], first),
                                "browser_playback_ms": None,
                            }
                            samples.append(result)
                            print(json.dumps({"language": language, "turn": turn + 1, **result}), flush=True)
                        except Exception as error:
                            failures += 1
                            print(json.dumps({"language": language, "turn": turn + 1, "failure": type(error).__name__}), flush=True)
                            if isinstance(error, TimeoutError):
                                break
                        finally:
                            await output.close()
            except Exception as error:
                print(json.dumps({"language": language, "setup_failure": type(error).__name__}), flush=True)
            values = sorted(sample["substantive_first_audio_ms"] for sample in samples)
            print(json.dumps({
                "language": language, "successful": len(values), "failed": failures,
                "unattempted": repetitions - len(values) - failures,
                "p50_ms": median(values) if values else None,
                "p95_ms": values[ceil(.95 * len(values)) - 1] if values else None,
            }), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repetitions", type=int, choices=range(1, 21), default=2)
    parser.add_argument("--ack", action="store_true")
    args = parser.parse_args()
    asyncio.run(run(args.repetitions, args.ack))
