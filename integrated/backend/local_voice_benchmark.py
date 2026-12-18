from collections import defaultdict
from io import BytesIO
import json
from math import ceil
from pathlib import Path
from statistics import median
from threading import Event, Thread
from time import perf_counter, process_time
import unicodedata
import wave

import psutil
from faster_whisper.audio import decode_audio
from piper_tts import PiperVoice

from .app.local_synthesis import MODELS, VOICES, render
from .app.local_speech import CUE_DIR, CUE_TEXT, LocalRecognizer, RATE

# Independently authored. These values have no link to banking data or organisers' recordings.
SAMPLES = {
    "en": ("The imaginary blue lantern costs four hundred rupees.", "Put seven wooden stars on the violet shelf."),
    "hi": ("काल्पनिक नीली लालटेन की कीमत चार सौ रुपये है।", "बैंगनी अलमारी में सात लकड़ी के सितारे रखिए।"),
    "hinglish": ("मेरी blue lantern की कीमत चार सौ rupees है।", "Violet shelf पर सात wooden stars रखिए।"),
}


def resample(wav: bytes) -> bytes:
    samples = decode_audio(BytesIO(wav), sampling_rate=RATE)
    return (samples.clip(-1, 1) * 32767).astype("<i2").tobytes()


def words(text: str) -> list[str]:
    normal = "".join(c if not unicodedata.category(c).startswith("P") else " " for c in text.casefold())
    return normal.split()


def distance(expected: list[str], actual: list[str]) -> int:
    row = list(range(len(actual) + 1))
    for index, left in enumerate(expected, 1):
        next_row = [index]
        for column, right in enumerate(actual, 1):
            next_row.append(min(row[column] + 1, next_row[-1] + 1, row[column - 1] + (left != right)))
        row = next_row
    return row[-1]


def summarise(values: list[float]) -> dict:
    return {"p50": round(median(values), 1), "p95": round(sorted(values)[ceil(len(values) * .95) - 1], 1)}


def run() -> None:
    app_process = psutil.Process()
    rss = []
    stop = Event()

    def sample_memory():
        while not stop.is_set():
            rss.append(app_process.memory_info().rss)
            stop.wait(.02)

    sampler = Thread(target=sample_memory, daemon=True)
    sampler.start()
    initial_rss = app_process.memory_info().rss
    results = defaultdict(list)
    try:
        voices = {}
        loads = {}
        CUE_DIR.mkdir(parents=True, exist_ok=True)
        for language, model in VOICES.items():
            start = perf_counter()
            voices[language] = PiperVoice.load(MODELS / model)
            loads[language] = round((perf_counter() - start) * 1000, 1)
            wav, _, _ = render(voices[language], CUE_TEXT[language], reply_language=language)
            staged = CUE_DIR / f"{language}.wav.tmp"
            staged.write_bytes(wav)
            staged.replace(CUE_DIR / f"{language}.wav")
        recognizer = LocalRecognizer()
        for iteration in range(3):
            for language, phrases in SAMPLES.items():
                for case, phrase in enumerate(phrases, 1):
                    cpu = process_time()
                    wav, first, tts = render(voices.get(language, voices["hi"]), phrase)
                    tts_cpu = process_time() - cpu
                    pcm = resample(wav)
                    cpu = process_time()
                    transcript, stt = recognizer.transcribe(pcm, language)
                    stt_cpu = process_time() - cpu
                    errors = distance(words(phrase), words(transcript))
                    result = {
                        "case": case, "iteration": iteration + 1, "cold_whisper": iteration == 0 and language == "en" and case == 1,
                        "audio_seconds": round(len(pcm) / (2 * RATE), 2),
                        "tts_first_ms": round(first, 1), "tts_ms": round(tts, 1), "stt_ms": round(stt, 1),
                        "tts_cpu_s": round(tts_cpu, 3), "stt_cpu_s": round(stt_cpu, 3),
                        "word_errors": errors, "words": len(words(phrase)), "transcript": transcript,
                    }
                    results[language].append(result)
                    print(json.dumps({"language": language, **result}), flush=True)
    finally:
        stop.set()
        sampler.join()
    rows = []
    for language, samples in results.items():
        warm = [row for row in samples if not row["cold_whisper"]]
        rows.append({
            "language": language, "completed": len(samples),
            "stt_warm_ms": summarise([row["stt_ms"] for row in warm]),
            "tts_first_ms": summarise([row["tts_first_ms"] for row in samples]),
            "tts_ms": summarise([row["tts_ms"] for row in samples]),
            "word_errors": sum(row["word_errors"] for row in samples),
            "words": sum(row["words"] for row in samples),
        })
    summary = {
        "rows": rows, "piper_load_ms": loads,
        "cold_whisper_ms": results["en"][0]["stt_ms"],
        "baseline_rss_mib": round(initial_rss / 2**20, 1), "peak_sampled_rss_mib": round(max(rss) / 2**20, 1),
        "tts_cpu_seconds": round(sum(row["tts_cpu_s"] for rows in results.values() for row in rows), 2),
        "stt_cpu_seconds": round(sum(row["stt_cpu_s"] for rows in results.values() for row in rows), 2),
        "logical_cpu_count": psutil.cpu_count(),
    }
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    run()
