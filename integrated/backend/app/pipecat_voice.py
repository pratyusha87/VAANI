import asyncio
import base64
from contextlib import aclosing, asynccontextmanager, suppress
from datetime import datetime, timezone
from time import perf_counter

from loguru import logger
from pipecat.frames.frames import (
    Frame, InputAudioRawFrame, InterimTranscriptionFrame, ProposedUserStartedSpeakingFrame,
    TranscriptionFrame,
)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.workers.runner import WorkerRunner

from .dialogue import Dialogue, SENSITIVE
from .outbound import deny_live_microphone
from .providers import CallSynthesis, LANGUAGES, RATE, STT_MODEL, synthesize, wave_bytes
from .voice import VoiceEvent, speech_payload

# Provider errors and transcripts must not enter the default developer logs.
logger.disable("pipecat")


class SarvamRecognition(FrameProcessor):
    def __init__(self, socket, packet_bytes: int):
        super().__init__()
        self.socket = socket
        self.buffer = bytearray()
        self.packet_bytes = packet_bytes
        self.speech_end: float | None = None

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, InputAudioRawFrame):
            deny_live_microphone()
            self.buffer.extend(frame.audio)
            if len(self.buffer) >= self.packet_bytes:
                encoded = base64.b64encode(wave_bytes(self.buffer)).decode()
                self.buffer.clear()
                await self.socket.transcribe(audio=encoded, sample_rate=RATE)
        else:
            await self.push_frame(frame, direction)

    async def receive_results(self):
        async for event in self.socket:
            data = getattr(event, "data", None)
            signal = getattr(data, "signal_type", None)
            if signal == "START_SPEECH":
                self.speech_end = None
                await self.push_frame(ProposedUserStartedSpeakingFrame())
            if signal == "END_SPEECH":
                self.speech_end = perf_counter()
            text = getattr(data, "transcript", None)
            if text and text.strip():
                await self.push_frame(TranscriptionFrame(
                    text.strip(), "caller", datetime.now(timezone.utc).isoformat(),
                    result={"endpoint": self.speech_end, "final": perf_counter()}, finalized=True,
                ))
            if getattr(event, "type", None) == "error":
                raise RuntimeError("Sarvam recognition failed")


class BrowserTurn(FrameProcessor):
    def __init__(self, dialogue: Dialogue, client, token: str, language: str, reuse_tts: bool):
        super().__init__()
        self.dialogue = dialogue
        self.client = client
        self.token = token
        self.language = language
        self.output: asyncio.Queue[VoiceEvent] = asyncio.Queue(maxsize=64)
        self.response: asyncio.Task | None = None
        self.synthesis = CallSynthesis(client, language) if reuse_tts else None

    async def interrupt(self, notify: bool = True) -> None:
        self.dialogue.invalidate_preview(self.token)
        if self.response and not self.response.done():
            self.response.cancel()
            with suppress(asyncio.CancelledError):
                await self.response
        self.response = None
        while not self.output.empty():
            self.output.get_nowait()
        if notify:
            self.output.put_nowait(VoiceEvent(type="interrupt"))

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, ProposedUserStartedSpeakingFrame) and direction == FrameDirection.DOWNSTREAM:
            await self.interrupt()
        elif isinstance(frame, (InterimTranscriptionFrame, TranscriptionFrame)):
            caption = SENSITIVE.sub("[redacted]", frame.text)
            await self.output.put(VoiceEvent(type="caption", text=caption))
            if isinstance(frame, TranscriptionFrame) and frame.finalized:
                if self.response and not self.response.done():
                    await self.interrupt()
                    await self.output.put(VoiceEvent(type="caption", text=caption))
                self.response = asyncio.create_task(self.respond(frame.text, frame.result))
        elif not isinstance(frame, InputAudioRawFrame):
            await self.push_frame(frame, direction)

    async def respond(self, transcript: str, timings: dict | None) -> None:
        metrics = {}
        if timings is not None and timings.get("endpoint") is not None:
            metrics["stt_after_endpoint"] = max(0, (timings["final"] - timings["endpoint"]) * 1000)
            await self.output.put(VoiceEvent(type="endpoint", metrics_ms={
                "endpoint_to_event": max(0, (perf_counter() - timings["endpoint"]) * 1000),
            }))
        try:
            result = await self.dialogue.turn(self.token, transcript)
            if result.inference_ms is not None:
                metrics["gemini"] = result.inference_ms
            await self.output.put(VoiceEvent(type="caption", text=result.answer))
            if result.confirmation_id:
                await self.output.put(VoiceEvent(
                    type="confirmation", text=result.answer, confirmation_id=result.confirmation_id,
                ))
            spoken = speech_payload(result.answer, local_display_only=result.local_display_only, language=self.language)
            started = perf_counter()
            stream = self.synthesis.chunks(spoken) if self.synthesis else synthesize(self.client, spoken, self.language)
            async with aclosing(stream):
                async for packet in stream:
                    if "tts_first_chunk" not in metrics:
                        metrics["tts_first_chunk"] = (perf_counter() - started) * 1000
                        if timings and timings.get("endpoint") is not None:
                            metrics["endpoint_to_first_audio"] = (perf_counter() - timings["endpoint"]) * 1000
                        await self.output.put(VoiceEvent(type="timing", metrics_ms=metrics))
                    for offset in range(0, len(packet), 3200):
                        await self.output.put(VoiceEvent(
                            type="audio", sample_rate=RATE,
                            pcm16_base64=base64.b64encode(packet[offset:offset+3200]).decode(),
                        ))
            await self.output.put(VoiceEvent(type="turn_end"))
        except asyncio.CancelledError:
            raise
        except Exception:
            await self.output.put(VoiceEvent(type="status", text="The voice response could not be completed."))


class PipecatStream:
    def __init__(self, worker: PipelineWorker, turn: BrowserTurn, runner_task: asyncio.Task):
        self.worker = worker
        self.turn = turn
        self.runner_task = runner_task

    async def send_pcm16(self, frame: bytes) -> None:
        if self.runner_task.done():
            raise RuntimeError("Speech pipeline has ended")
        await self.worker.queue_frame(InputAudioRawFrame(frame, RATE, 1))

    async def interrupt(self) -> None:
        await self.turn.interrupt()

    async def events(self):
        while True:
            pending = asyncio.create_task(self.turn.output.get())
            try:
                done, _ = await asyncio.wait({pending, self.runner_task}, return_when=asyncio.FIRST_COMPLETED)
                if pending in done:
                    yield pending.result()
                else:
                    yield VoiceEvent(type="status", text="The speech session ended.")
                    return
            finally:
                if not pending.done():
                    pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)


class PipecatVoice:
    def __init__(self, speech, dialogue: Dialogue):
        self.speech = speech
        self.dialogue = dialogue
        self.tuned = True
        self.reuse_tts = False

    @asynccontextmanager
    async def open_call(self, token: str, language: str, sample_rate: int):
        deny_live_microphone()
        if sample_rate != RATE:
            raise ValueError("Live audio requires mono 16 kHz PCM")
        vad_tuning = {"negative_frames_count": "10"} if self.tuned else {}
        async with self.speech.speech_to_text_streaming.connect(
            model=STT_MODEL, sample_rate=str(RATE), language_code=LANGUAGES[language],
            mode="codemix" if language == "hinglish" else "transcribe",
            vad_signals="true",
            **vad_tuning,
        ) as socket:
            turn = BrowserTurn(self.dialogue, self.speech, token, language, reuse_tts=self.reuse_tts)
            stt = SarvamRecognition(socket, packet_bytes=1280 if self.tuned else 3200)
            worker = PipelineWorker(
                Pipeline([stt, turn]), params=PipelineParams(audio_in_sample_rate=RATE),
                enable_rtvi=False, idle_timeout_secs=30,
            )
            runner = WorkerRunner(handle_sigint=False)
            started = asyncio.Event()

            @worker.event_handler("on_pipeline_started")
            async def mark_ready(worker, frame):
                started.set()

            await runner.add_workers(worker)
            task = asyncio.create_task(runner.run())

            async def receive():
                try:
                    await stt.receive_results()
                except Exception:
                    await turn.output.put(VoiceEvent(type="status", text="Speech recognition disconnected."))

            receiving = None
            try:
                await asyncio.wait_for(started.wait(), 8)
                receiving = asyncio.create_task(receive())
                yield PipecatStream(worker, turn, task)
            finally:
                with suppress(Exception):
                    await turn.interrupt(notify=False)
                if turn.synthesis:
                    await turn.synthesis.close()
                if receiving:
                    receiving.cancel()
                    await asyncio.gather(receiving, return_exceptions=True)
                if not task.done():
                    await runner.cancel()
                await asyncio.gather(task, return_exceptions=True)
