"""Compare cached multilingual Whisper models on synthetic, non-banking fixtures."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter, process_time
import unicodedata

from faster_whisper import WhisperModel
from huggingface_hub import try_to_load_from_cache
import numpy as np
from piper_tts import PiperVoice
import psutil

from .local_voice_benchmark import MODELS, VOICES, render, resample, summarise

FIXTURES = {
    "en": (
        ("Show me my savings balance.", (("balance",), ("savings",))),
        ("Temporarily block my debit card.", (("temporarily", "temporary"), ("block",), ("debit",))),
    ),
    "hi": (
        ("मेरे बचत खाते का बैलेंस बताइए।", (("बचत",), ("खाते", "खाता"), ("बैलेंस", "बैलन्स"))),
        ("मेरा डेबिट कार्ड अस्थायी रूप से ब्लॉक करें।", (("डेबिट",), ("अस्थायी",), ("ब्लॉक",))),
    ),
    "hinglish": (
        ("मेरा savings account balance बता दीजिए।", (("savings", "सेविंग्स"), ("account", "अकाउंट"), ("balance", "बैलेंस", "बैलन्स"))),
        ("मेरा debit card temporarily block कर दीजिए।", (("debit", "डेबिट"), ("temporarily", "टेम्पररी", "टेम्पररिली"), ("block", "ब्लॉक"))),
    ),
}
CONFIGS = (
    ("small", "int8", 4, 1, "auto"),
    ("tiny", "int8", 4, 1, "hi"),
    ("base", "int8", 4, 1, "hi"),
    ("small", "int8", 4, 1, "hi"),
    ("base", "int8", 2, 1, "hi"),
    ("base", "int8", 4, 3, "hi"),
    ("base", "float32", 4, 1, "hi"),
    ("tiny", "int8", 4, 1, "auto"),
    ("tiny", "int8", 2, 1, "hi"),
    ("tiny", "int8", 4, 1, "hi-context"),
    ("tiny", "int8", 4, 1, "hi-no-vad"),
)


def samples() -> None:
    root = Path(".vaani/recognition")
    root.mkdir(exist_ok=True)
    for language, examples in FIXTURES.items():
        voice_id = "en" if language == "en" else "hi"
        voice = PiperVoice.load(MODELS / VOICES[voice_id])
        for i, (phrase, _) in enumerate(examples):
            (root / f"{language}-{i}.pcm").write_bytes(resample(render(voice, phrase)[0]))


def compare(index: int) -> None:
    name, compute, threads, beam, mixed = CONFIGS[index]
    cached = try_to_load_from_cache(f"Systran/faster-whisper-{name}", "model.bin")
    if not isinstance(cached, str):
        raise FileNotFoundError(name)
    start = perf_counter()
    model = WhisperModel(str(Path(cached).parent), device="cpu", compute_type=compute,
                         cpu_threads=threads, local_files_only=True)
    load_ms = round((perf_counter() - start) * 1000, 1)
    cpu = process_time()
    wall = perf_counter()
    results = {}
    # Discard model startup work from warm latency.
    first = np.fromfile(".vaani/recognition/en-0.pcm", dtype="<i2").astype(np.float32) / 32768
    list(model.transcribe(first, language="en", beam_size=1, vad_filter=True)[0])
    for language, examples in FIXTURES.items():
        hits = total = 0
        recognised = []
        timings = []
        for i, (_, entities) in enumerate(examples):
            audio = np.fromfile(f".vaani/recognition/{language}-{i}.pcm", dtype="<i2").astype(np.float32) / 32768
            started = perf_counter()
            segments, _ = model.transcribe(
                audio, language=(None if mixed == "auto" else "hi") if language == "hinglish" else language,
                beam_size=beam, vad_filter=mixed != "hi-no-vad", condition_on_previous_text=False,
                initial_prompt="यह हिंदी बैंकिंग बातचीत है।" if mixed == "hi-context" and language != "en" else None,
            )
            output = " ".join(segment.text.strip() for segment in segments)
            recognised.append(output)
            timings.append((perf_counter() - started) * 1000)
            words = set("".join(" " if unicodedata.category(c).startswith("P") else c for c in output.casefold()).split())
            hits += sum(bool(words.intersection(variants)) for variants in entities)
            total += len(entities)
        results[language] = {**summarise(timings), "entities": [hits, total], "synthetic_transcripts": recognised}
    print(json.dumps({"model": name, "compute": compute, "threads": threads, "beam": beam, "mixed": mixed,
                      "load_ms": load_ms, "rss_mib": round(psutil.Process().memory_info().rss / 2**20),
                      "average_cpu_cores": round((process_time() - cpu) / (perf_counter() - wall), 2),
                      "results": results}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=int)
    args = parser.parse_args()
    if args.config is not None:
        compare(args.config)
    else:
        samples()
        for i in range(len(CONFIGS)):
            subprocess.run([sys.executable, "-m", "backend.recognition_benchmark", "--config", str(i)], check=True)
