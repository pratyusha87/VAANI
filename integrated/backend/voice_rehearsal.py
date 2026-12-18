"""Paired offline rehearsal on independently authored speech fixtures."""
import argparse
import json
from pathlib import Path
from time import perf_counter, process_time
import unicodedata

from faster_whisper import WhisperModel
from huggingface_hub import try_to_load_from_cache
import numpy as np
import psutil
from piper_tts import PiperVoice

from .app.dialogue import clear_intent
from .app.local_speech import INDIC_MODEL, IndicConformer
from .local_voice_benchmark import distance, words
from .local_voice_benchmark import MODELS, VOICES, render, resample, summarise

CASES = {
    "hi": (
        ("मेरे बचत खाते का बैलेंस बताइए।", ("बचत/bachat", "खाते/खाता/khate/khata", "बैलेंस/बैलन्स/balance"), "read"),
        ("मेरा डेबिट कार्ड अस्थायी रूप से ब्लॉक करें।", ("डेबिट/debit", "अस्थायी/asthai/temporary/temporarily", "ब्लॉक/block"), "debit_action"),
        ("मेरे पिछले लेनदेन दिखाइए।", ("लेनदेन/transactions", "पिछले/last/pichle"), "read"),
        ("मेरी सावधि जमा दिखाइए।", ("सावधि/fixed", "जमा/deposit/jama"), "read"),
        ("मुझे किसी कर्मचारी से बात करनी है।", ("कर्मचारी/karmachari/representative",), "handoff"),
    ),
    "hinglish": (
        ("मेरा savings account balance बता दीजिए।", ("savings/सेविंग्स", "account/अकाउंट", "balance/बैलेंस/बैलन्स"), "read"),
        ("मेरा debit card temporarily block कर दीजिए।", ("debit/डेबिट", "temporarily/temporary/टेम्पररी", "block/ब्लॉक"), "debit_action"),
        ("Last transactions दिखाइए।", ("last/लास्ट", "transactions/ट्रांजैक्शंस"), "read"),
        ("मेरा fixed deposit दिखाइए।", ("fixed/फिक्स्ड", "deposit/डिपॉजिट/डिपॉज़िट"), "read"),
        ("मुझे bank के किसी representative से बात करनी है।", ("representative/रिप्रेजेंटेटिव/प्रतिनिधि",), "handoff"),
    ),
}
ROOT = Path(".vaani/rehearsal")


def evaluate(only: str | None = None) -> None:
    ROOT.mkdir(exist_ok=True)
    voice = PiperVoice.load(MODELS / VOICES["hi"])
    clips = {}
    for language, cases in CASES.items():
        for index, (phrase, _, _) in enumerate(cases):
            path = ROOT / f"{language}-{index}.pcm"
            if not path.is_file():
                path.write_bytes(resample(render(voice, phrase)[0]))
            clips[language, index] = np.frombuffer(path.read_bytes(), dtype="<i2").astype(np.float32) / 32768

    tiny = try_to_load_from_cache("Systran/faster-whisper-tiny", "model.bin")
    if not isinstance(tiny, str):
        raise FileNotFoundError("Tiny cache")
    for label, location, locales in (
        ("indicconformer", INDIC_MODEL, tuple(CASES)),
        ("tiny", Path(tiny).parent, tuple(CASES)),
        ("hi", Path(".vaani/asr-models/hi"), ("hi",)),
        ("hinglish", Path(".vaani/asr-models/hinglish"), ("hinglish", "hi")),
    ):
        if only and label != only:
            continue
        model_file = "model.int8-matmul.onnx" if label == "indicconformer" else "model.bin"
        if not (location / model_file).is_file():
            print(json.dumps({"model": label, "status": "missing"}), flush=True)
            continue
        if label == "indicconformer":
            model = IndicConformer()
            decode = model.decode
        else:
            model = WhisperModel(str(location), device="cpu", compute_type="int8", cpu_threads=4, local_files_only=True)
            def decode(samples):
                segments, _ = model.transcribe(samples, language="hi", beam_size=1, vad_filter=True,
                                               condition_on_previous_text=False)
                return " ".join(segment.text.strip() for segment in segments)
        decode(clips["hi", 0])
        for language in locales:
            timing = []
            cpu_start = process_time()
            wall_start = perf_counter()
            correct = total = routed = errors = reference_words = 0
            out = []
            for index, (reference, entities, expected) in enumerate(CASES[language]):
                start = perf_counter()
                transcript = decode(clips[language, index])
                errors += distance(words(reference), words(transcript))
                reference_words += len(words(reference))
                timing.append((perf_counter() - start) * 1000)
                term_words = set("".join(" " if unicodedata.category(c).startswith("P") else c
                                    for c in transcript.casefold()).split())
                correct += sum(bool(term_words.intersection(entity.split("/"))) for entity in entities)
                total += len(entities)
                intent = clear_intent(transcript)
                routed += bool(intent and intent.intent == expected)
                out.append(transcript)
            print(json.dumps({"model": label, "language": language, "terms": [correct, total],
                              "routed": [routed, len(timing)], "word_errors": [errors, reference_words],
                              "process_rss_mib": round(psutil.Process().memory_info().rss / 2**20),
                              "avg_cpu_cores": round((process_time()-cpu_start)/(perf_counter()-wall_start),2), **summarise(timing), "synthetic": out}), flush=True)
        del model


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=("indicconformer", "tiny", "hi", "hinglish"))
    evaluate(parser.parse_args().model)
