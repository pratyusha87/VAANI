# Local speech models

The application runs speech recognition and playback on the same machine as the demo. These model files are separate downloads. Keep them outside Git. Check upstream terms for your intended use. All relative paths below start inside `integrated/`.

| Language | Recognition setup |
| --- | --- |
| English | Cache [faster-whisper Base](https://huggingface.co/Systran/faster-whisper-base/tree/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66) in the standard Hugging Face cache. The default mode falls back to cached [Tiny](https://huggingface.co/Systran/faster-whisper-tiny). |
| Hindi | Place `model.int8-matmul.onnx` and `tokens.txt` from the [IndicConformer Hindi export](https://huggingface.co/ngiftsun/indicconformer-hi-int8-sherpa/tree/7c3806fe01eb9b50784f09fe22cfeabf642c218e) in `.vaani/asr-models/indicconformer/`. |
| Hinglish | Place the [Swift conversion](https://huggingface.co/itsskofficial/livewhisper-hinglish-swift/tree/abf53e5d18775deaa07555c9b5ac1e2c14377e1c) files in `.vaani/asr-models/hinglish/`. Include `model.bin`, `config.json`, `tokenizer.json` and the vocabulary. |

For playback put all four files below in `.vaani/piper/`. Use each model's matching configuration.

- English uses `en_US-lessac-medium.onnx` and `en_US-lessac-medium.onnx.json`.
- Hindi and Hinglish use `hi_IN-priyamvada-medium.onnx` and `hi_IN-priyamvada-medium.onnx.json`.

Restart the API after installing files. Allow time for local speech models to load. The app checks the local cache and does not fetch model weights at runtime. Try **Trust centre → Audio check** to test your microphone independently. If a model is missing, use text while completing setup.

Keep `VAANI_ENGLISH_STT=auto` in the local configuration for automatic selection. Other English choices are `base` and `tiny`. The Hindi and Hinglish settings default to `auto`. See [component credits](THIRD_PARTY_REGISTER.md).
