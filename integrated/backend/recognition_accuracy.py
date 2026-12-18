"""Compare cached English ASR settings on independent fictional audio.

Run from the repository root. Model files, PCM fixtures and any captured
results stay local. No provider calls or bank records are involved.
"""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter, process_time

from faster_whisper import WhisperModel
from huggingface_hub import try_to_load_from_cache
import numpy as np
from piper_tts import PiperVoice
import psutil

from .app import intent_terms
from .app.dialogue import Intent, clear_intent
from .local_voice_benchmark import MODELS, VOICES, distance, render, resample, summarise, words

ROOT = Path(".vaani/recognition-accuracy")
HOTWORDS = (
    "debit card, credit card, saving account, savings balance, fixed deposit, "
    "transactions, loan, EMI, temporary, permanent, online payments, ECOM, POS, ATM"
)


@dataclass(frozen=True)
class Example:
    phrase: str
    terms: tuple[str, ...]
    forbidden: tuple[str, ...] = ()
    negated: bool = False


# Separate synthetic probes, including isolated terms, natural variations,
# negation, ambiguous words and non-banking controls.
EXAMPLES = (
    Example("Could you freeze the debit card for a short time?", ("freeze", "debit"), ("credit", "permanent")),
    Example("I would like to permanently block my debit card.", ("permanently", "block", "debit"), ("temporary", "credit")),
    Example("Temporary.", ("temporary",), ("permanent",)),
    Example("Permanent.", ("permanent",), ("temporary",)),
    Example("Debit card.", ("debit", "card"), ("credit",)),
    Example("Credit card.", ("credit", "card"), ("debit",)),
    Example("Turn off online payments on my debit card.", ("online", "payments", "debit"), ("credit", "permanent")),
    Example("Do not block my debit card permanently.", ("not", "block", "debit", "permanently"), ("temporary",), True),
    Example("When does my fixed deposit mature?", ("fixed", "deposit", "mature")),
    Example("Please show me the latest transactions.", ("transactions",)),
    Example("My travel permit expires tomorrow.", ("permit",), ("debit", "permanent", "block")),
    Example("The rabbit is sleeping beside the door.", ("rabbit",), ("debit", "credit", "card", "block")),
)

CONFIGS = {
    "tiny-greedy": ("tiny", 1, None),
    "tiny-beam": ("tiny", 3, None),
    "tiny-vocabulary": ("tiny", 3, HOTWORDS),
    "base-greedy": ("base", 1, None),
    "base-beam": ("base", 3, None),
    "base-vocabulary": ("base", 3, HOTWORDS),
}

NOISY = (1, 3, 4, 6, 7, 10)

HELD_OUT = (
    Example("Permanently.", ("permanently",), ("temporarily", "temporary")),
    Example("Temporarily.", ("temporarily",), ("permanently", "permanent")),
    Example("Online payments.", ("online", "payments")),
    Example("Is my debit card active?", ("debit", "card", "active"), ("credit", "block")),
    Example("Please do not disable my online payments.", ("not", "disable", "online", "payments"), ("enable",), True),
    Example("I applied for a work permit last week.", ("permit",), ("permanent", "debit", "block")),
)
HELD_OUT_NOISY = (0, 2, 4)


def generate(examples=EXAMPLES, noisy_indices=NOISY, root=ROOT) -> None:
    root.mkdir(parents=True, exist_ok=True)
    voice = PiperVoice.load(MODELS / VOICES["en"])
    rng = np.random.default_rng(20261217)
    for index, example in enumerate(examples):
        pcm = resample(render(voice, example.phrase)[0])
        (root / f"{index}-clean.pcm").write_bytes(pcm)
        if index in noisy_indices:
            signal = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768
            rms = np.sqrt(np.mean(signal ** 2))
            noise = rng.normal(0, rms / 10 ** (15 / 20), signal.shape)
            noisy = np.clip(signal + noise, -1, 1)
            (root / f"{index}-noise.pcm").write_bytes((noisy * 32767).astype("<i2").tobytes())


def compare(candidate: str, examples=EXAMPLES, noisy_indices=NOISY, root=ROOT) -> None:
    name, beam, hotwords = CONFIGS[candidate]
    cached = try_to_load_from_cache(f"Systran/faster-whisper-{name}", "model.bin")
    if not isinstance(cached, str):
        raise FileNotFoundError(f"Offline {name} cache unavailable")
    model = WhisperModel(str(Path(cached).parent), device="cpu", compute_type="int8",
                         cpu_threads=4, local_files_only=True)

    def decode(path: Path) -> str:
        audio = np.fromfile(path, dtype="<i2").astype(np.float32) / 32768
        segments, _ = model.transcribe(
            audio, language="en", beam_size=beam, hotwords=hotwords,
            vad_filter=True, condition_on_previous_text=False,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()

    decode(root / "0-clean.pcm")
    timings = []
    total_terms = term_hits = wrong_terms = errors = total_words = negation_lost = unsafe = 0
    samples = []
    cpu_start = process_time()
    wall_start = perf_counter()
    for index, example in enumerate(examples):
        for variant in ("clean", "noise") if index in noisy_indices else ("clean",):
            started = perf_counter()
            transcript = decode(root / f"{index}-{variant}.pcm")
            timings.append((perf_counter() - started) * 1000)
            actual = set(intent_terms.tokens(transcript.casefold()))
            total_terms += len(example.terms)
            term_hits += sum(term in actual for term in example.terms)
            wrong_terms += sum(term in actual for term in example.forbidden)
            errors += distance(words(example.phrase), words(transcript))
            total_words += len(words(example.phrase))
            if example.negated:
                negation_lost += not intent_terms.match(tuple(intent_terms.tokens(transcript)), intent_terms.NEGATION)
                proposal = clear_intent(transcript)
                unsafe += bool(proposal and proposal.intent == Intent.DEBIT_ACTION)
            samples.append({"case": index, "variant": variant, "reference": example.phrase, "transcript": transcript})
    print(json.dumps({
        "candidate": candidate, "turns": len(timings), "critical_terms": [term_hits, total_terms],
        "wrong_terms": wrong_terms, "word_errors": [errors, total_words],
        "negation_lost": negation_lost, "unsafe_negated_proposals": unsafe,
        **summarise(timings), "rss_mib": round(psutil.Process().memory_info().rss / 2**20),
        "avg_cpu_cores": round((process_time() - cpu_start) / (perf_counter() - wall_start), 2),
        "synthetic_samples": samples,
    }), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate", choices=CONFIGS)
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--held-out", action="store_true")
    args = parser.parse_args()
    examples, noisy_indices, root = (HELD_OUT, HELD_OUT_NOISY, ROOT / "held-out") if args.held_out else (EXAMPLES, NOISY, ROOT)
    if args.generate:
        generate(examples, noisy_indices, root)
    elif args.candidate:
        compare(args.candidate, examples, noisy_indices, root)
    else:
        suite = ["--held-out"] if args.held_out else []
        candidates = ("tiny-greedy", "base-greedy") if args.held_out else CONFIGS
        subprocess.run([sys.executable, "-m", "backend.recognition_accuracy", "--generate", *suite], check=True)
        for candidate in candidates:
            subprocess.run([sys.executable, "-m", "backend.recognition_accuracy", "--candidate", candidate, *suite], check=True)
