"""Redacted local activity and explicitly labelled historical evidence."""

from math import ceil
from statistics import median

from .banking import Capability

EVENTS = (
    "call.started", "call.ended", "auth.approved", "banking.read", "banking.denied",
    "banking.inputs_unavailable", "knowledge.answered", "knowledge.unavailable",
    "debit.prepared", "debit.confirmation_rejected", "debit.outcome_verified",
    "debit.outcome_unknown", "handoff.requested", "handoff.accepted", "handoff.agent_update",
    *(f"banking.read.{capability.value}" for capability in Capability),
)

# Recorded synthetic voice_latency output in docs/PROGRESS.md, first turn and warm STT.
# This probe stops at server PCM and does not measure browser or customer audio.
LANGUAGE_SAMPLES = {
    "en": [(4170, 262, 136, 3310, 0, 460), (1677, 273, 122, 702, 0, 524)],
    "hi": [(2026, 167, 122, 1215, 0, 459), (1338, 161, 83, 560, 0, 475)],
    "hinglish": [(6394, 288, 128, 3769, 0, 2154), (9463, 272, 75, 7718, 0, 1337)],
}
STAGES = ("substantive_ms", "endpoint_ms", "stt_final_ms", "llm_first_token_ms",
          "validation_ms", "tts_first_audio_ms")


def latency_evidence() -> list[dict]:
    rows = []
    for language, samples in LANGUAGE_SAMPLES.items():
        elapsed = sorted(sample[0] for sample in samples)
        rows.append({
            "language": language,
            "successful": len(samples),
            "failed": 0,
            "p50_ms": median(elapsed),
            "p95_ms": elapsed[ceil(.95 * len(elapsed)) - 1],
            "first_turn": dict(zip(STAGES, samples[0], strict=True)),
            "warm_stt": dict(zip(STAGES, samples[1], strict=True)),
        })
    return rows

# Repeated offline Piper-to-Whisper run recorded in docs/PROGRESS.md.
# Six generated utterances per language, with English cold STT excluded from warm percentiles.
LOCAL_SPEECH_EVIDENCE = (
    {"language": "en", "samples": 6, "warm_samples": 5, "stt_p50_ms": 4844.3, "stt_p95_ms": 4993.4,
     "piper_first_p50_ms": 284.1, "piper_first_p95_ms": 969.0, "word_edits": 7, "reference_words": 48},
    {"language": "hi", "samples": 6, "warm_samples": 6, "stt_p50_ms": 5762.0, "stt_p95_ms": 5941.3,
     "piper_first_p50_ms": 421.7, "piper_first_p95_ms": 447.6, "word_edits": 31, "reference_words": 51},
    {"language": "hinglish", "samples": 6, "warm_samples": 6, "stt_p50_ms": 9672.7, "stt_p95_ms": 11171.1,
     "piper_first_p50_ms": 350.1, "piper_first_p95_ms": 532.8, "word_edits": 30, "reference_words": 48},
)
