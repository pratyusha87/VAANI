# Component credits

The customer workspace adapts the original [VAANI frontend](../VAANI/frontend/src/) by Pratyusha. The integrated version retains its visual style and navigation and adds TypeScript components, a local voice path, server-controlled access and verified simulated actions.

- The frontend uses React, Vite, Lucide React and Fontsource packages for DM Sans, Manrope and Playfair Display. See the [lockfile](frontend/package-lock.json) for resolved versions and package metadata. Retain the applicable Lucide, Feather and font notices in builds.
- The backend uses FastAPI, SQLite, faster-whisper, sherpa-onnx and Piper. Version constraints are recorded in [backend/](backend/).
- The Hindi recognition export credits [AI4Bharat](https://huggingface.co/ai4bharat/indicconformer_stt_hi_hybrid_ctc_rnnt_large) and the [community converter](https://huggingface.co/ngiftsun/indicconformer-hi-int8-sherpa). The Hinglish model derives from [Oriserve Swift](https://huggingface.co/Oriserve/Whisper-Hindi2Hinglish-Swift). See [model setup](MODELS.md) for the specific conversions.
- Model weights, training datasets, speech recordings, banking records and knowledge documents are excluded. Consult each upstream licence before redistribution.
